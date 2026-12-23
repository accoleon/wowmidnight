-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_60_world_lootid_assignment.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 225 -- item 120''s difficulty already carries a
-- creature_loot_template, report the rows with no table anywhere instead of
-- inventing them".
-- ===========================================================================
-- SCHEMA FACTS (read-only against the live world DB, 2026-09-29)
-- There is no LootID on creature_template in this build:
--   SHOW COLUMNS FROM creature_template LIKE '%oot%';     -- returns nothing
-- The loot key is difficulty-indexed, on creature_template_difficulty:
--   Field             Type          Null  Key  Default
--   Entry             int unsigned  NO    PRI  NULL
--   DifficultyID      int           NO    PRI  0
--   ... (scaling / type-flag / gold columns) ...
--   LootID            int unsigned  NO         0     <- the field this file sets
--   PickPocketLootID  int unsigned  NO         0
--   SkinLootID        int unsigned  NO         0
-- The core reads exactly that row: Creature::GetLootId() returns m_lootId when
-- set, else GetCreatureDifficulty()->LootID
-- (trinitycore/src/server/game/Entities/Creature/Creature.cpp:1354-1359).
-- 0 means "no loot": the row is never consulted, whatever creature_loot_template
-- may hold under that creature''s own
-- convention is that a creature''s per-creature QuestItem list (the other side of item 120):
--   creature_questitem: CreatureEntry, DifficultyID, Idx (PRI), ItemId.
-- HOUSE PATTERN FOLLOWED
-- * 2026_09_27_04_world_creature_questitem_only_loot_rows.sql -- item 120''s own entry (or by the LootID one of its other
-- difficulties uses). Assigning the LootID makes that existing table reachable.
-- Nothing is authored and no creature whose table exists nowhere is touched.
--   SELECT COUNT(DISTINCT cq.CreatureEntry) FROM creature_questitem cq;
--     -> 29 942
--   -- the population: carriers whose difficulty has no loot table
--   SELECT COUNT(DISTINCT cq.CreatureEntry) FROM creature_questitem cq
--     JOIN creature_template_difficulty d
--       ON d.Entry = cq.CreatureEntry AND d.DifficultyID = cq.DifficultyID
--    WHERE d.LootID = 0;
--     -> 26 804
--   -- its (creature, difficulty) pairs
--   SELECT COUNT(*) FROM (SELECT cq.CreatureEntry, cq.DifficultyID
--     FROM creature_questitem cq JOIN creature_template_difficulty d
--    WHERE d.LootID = 0 GROUP BY 1, 2) x;
--     -> 36 373
-- WHAT THIS FILE ASSIGNS (935 pairs / 980 rows)
-- 1. THE CREATURE''s own entry and no
--    difficulty row points at them. Every LootID = 0 row of the creature gets
--    LootID = Entry (statement 1).
--    For 43 of the 904 the creature also uses another LootID at another
--    difficulty -- the Blizzard difficulty-variant layout. Example: Onyxia 10184
--    has DifficultyID 3 -> 10184 and 4 -> 36538, both 0 -> 10184 here. Every one
--    of the 43 already uses LootID = its own Entry at some difficulty (checked:
--    SELECT COUNT(DISTINCT Entry) FROM creature_template_difficulty
--     WHERE Entry IN (the 43) AND LootID = Entry;  -> 43), so the table keyed by
--    the creature's own entry wins and the sibling's table stays in use by that
--    sibling difficulty.
--    Two of the 904 have BOTH an own-entry table and a single sibling table, and
--    no difficulty that uses their own key -- 17536 Nazan (own table 17536,
--    DifficultyID 2 points at the copy 18432) and 23980 Ingvar the Plunderer
--    (own table 23980, DifficultyID 2 points at the copy 31674). Their own-entry
--    tables do carry quest items (creature_loot_template 17536 holds Item 23901,
--    QuestRequired = 1), so the same rule applies; both are named here so a later
--    pass can second-guess them.
-- 2. NO OWN TABLE, ONE SIBLING TABLE -- 13 creatures, 13 pairs, 19 rows.
--    The creature''s entry, so the deficient difficulty gets that LootID
--    (statements 2-13). Targets: 8891 (8889, 8890), 8929 (10076), 21104 (21148),
--    24960 (24966), 30819 (26692), 31561 (27656), 31591 (29117), 31596 (29118),
--    31599 (29216), 31607 (29217), 31609 (29335), 30921 (31321).
-- WHAT THIS FILE DELIBERATELY DOES NOT TOUCH
-- * 16 pairs / 16 creatures with NO table anywhere: no table is keyed by the
--   creature''s entry nor
--   by any difficulty''s family-B rows (a quest item the client declares on a
--   creature that carries no table). None is invented here. Reported with them:

DELETE FROM `creature_template_difficulty` WHERE `Entry` IN (808, 42938, 47132, 47136, 74351, 74353, 74363, 74380, 74382, 74980, 74983, 75058, 75135, 75285, 75286, 76036, 76037, 76038, 76039, 77232);
INSERT INTO `creature_template_difficulty` (`Entry`, `DifficultyID`, `LevelScalingDeltaMin`, `LevelScalingDeltaMax`, `ContentTuningID`, `HealthScalingExpansion`, `HealthModifier`, `ManaModifier`, `CreatureDifficultyID`, `TypeFlags`, `LootID`, `PickPocketLootID`, `GoldMin`, `GoldMax`, `StaticFlags1`, `VerifiedBuild`) VALUES
(808, 0, 0, 0, 1477, 0, 2, 1, 589, 2147483648, 808, 808, 1, 6, 268959744, 44325),
(808, 1, 0, 0, 1477, 0, 2, 1, 589, 2147483648, 808, 808, 1, 6, 268959744, 40593),
(42938, 0, 0, 0, 73, 0, 2, 1, 52724, 2147483720, 42938, 0, 1, 5, 524288, 44730),
(42938, 1, 0, 0, 73, 0, 2, 1, 52724, 2147483720, 42938, 0, 1, 5, 524288, 44730),
(47132, 0, 0, 0, 0, 0, 1, 1, 44108, 72, 47132, 0, 0, 0, 524288, 0),
(47132, 1, 1, 1, 213, 0, 1, 1, 44108, 72, 47132, 0, 0, 0, 524288, 45745),
(47132, 2, 1, 1, 213, 3, 1.25, 1, 44109, 72, 47132, 0, 0, 0, 524288, -1),
(47136, 0, 0, 0, 0, 0, 5, 2, 44089, 72, 47136, 0, 0, 0, 524288, 0),
(47136, 1, 1, 1, 213, 0, 5, 2, 44089, 72, 47136, 0, 0, 0, 524288, 45745),
(47136, 2, 1, 1, 213, 3, 5, 2, 44090, 72, 47136, 0, 0, 0, 524288, -1),
(74351, 0, 0, 0, 0, 0, 5, 1, 70751, 72, 74351, 0, 0, 0, 0, 0),
(74351, 1, 0, 0, 200, 0, 5, 1, 70751, 72, 74351, 0, 0, 0, 268435456, 60257),
(74353, 0, 0, 0, 0, 0, 5, 2, 70753, 268435528, 74353, 0, 0, 0, 0, 0),
(74353, 1, 1, 1, 200, 0, 5, 2, 70753, 268435528, 74353, 0, 0, 0, 268435456, 60257),
(74363, 0, 0, 0, 0, 0, 3.5, 2, 70763, 72, 74363, 0, 0, 0, 0, 0),
(74363, 1, 1, 1, 200, 0, 3.5, 2, 70763, 72, 74363, 0, 0, 0, 268435456, 60257),
(74380, 0, 0, 0, 0, 0, 5, 2, 70780, 72, 74380, 0, 0, 0, 0, 0),
(74380, 1, 1, 1, 200, 0, 5, 2, 70780, 72, 74380, 0, 0, 0, 268435456, 60257),
(74382, 0, 0, 0, 0, 0, 5, 2, 70782, 268435528, 74382, 0, 0, 0, 0, 0),
(74382, 1, 1, 1, 200, 0, 5, 2, 70782, 268435528, 74382, 0, 0, 0, 268435456, 60257),
(74980, 0, 0, 0, 0, 0, 5, 2, 71410, 72, 74980, 0, 0, 0, 0, 0),
(74980, 1, 1, 1, 200, 0, 5, 2, 71410, 72, 74980, 0, 0, 0, 268435456, 60257),
(74983, 0, 0, 0, 0, 0, 5, 1, 71413, 72, 74983, 0, 0, 0, 0, 0),
(74983, 1, 0, 0, 200, 0, 5, 1, 71413, 72, 74983, 0, 0, 0, 268435456, 60257),
(75058, 0, 0, 0, 0, 0, 5, 2, 71492, 268435528, 75058, 0, 0, 0, 0, 0),
(75058, 1, 1, 1, 200, 0, 5, 2, 71492, 268435528, 75058, 0, 0, 0, 268435456, 60257),
(75135, 0, 0, 0, 0, 0, 0.5, 1, 71569, 72, 75135, 0, 0, 0, 0, 0),
(75285, 0, 0, 0, 0, 0, 5, 2, 71720, 72, 75285, 0, 0, 0, 0, 0),
(75285, 1, 1, 1, 200, 0, 5, 2, 71720, 72, 75285, 0, 0, 0, 268435456, 60257),
(75286, 0, 0, 0, 0, 0, 5, 1, 71721, 72, 75286, 0, 0, 0, 0, 0),
(75286, 1, 0, 0, 200, 0, 5, 1, 71721, 72, 75286, 0, 0, 0, 268435456, 60257),
(76036, 0, 0, 0, 0, 0, 3.5, 2, 72481, 72, 76036, 0, 0, 0, 0, 0),
(76036, 1, 1, 1, 200, 0, 3.5, 2, 72481, 72, 76036, 0, 0, 0, 268435456, 60257),
(76037, 0, 0, 0, 0, 0, 5, 2, 72482, 72, 76037, 0, 0, 0, 0, 0),
(76037, 1, 1, 1, 200, 0, 5, 2, 72482, 72, 76037, 0, 0, 0, 268435456, 60257),
(76038, 0, 0, 0, 0, 0, 5, 2, 72483, 268435528, 76038, 0, 0, 0, 0, 0),
(76038, 1, 1, 1, 200, 0, 5, 2, 72483, 268435528, 76038, 0, 0, 0, 268435456, 60257),
(76039, 0, 0, 0, 0, 0, 5, 2, 72484, 268435528, 76039, 0, 0, 0, 0, 0),
(76039, 1, 1, 1, 200, 0, 5, 2, 72484, 268435528, 76039, 0, 0, 0, 268435456, 60257),
(77232, 0, 0, 0, 0, 0, 5, 1, 73995, 72, 77232, 0, 0, 0, 0, 0),
(77232, 1, 0, 0, 200, 0, 5, 1, 73995, 72, 77232, 0, 0, 0, 268435456, 60257);
UPDATE `creature_template_difficulty` SET `LootID`=636 WHERE `Entry`=636 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=657 WHERE `Entry`=657 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=1165 WHERE `Entry`=1165 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=1167 WHERE `Entry`=1167 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=1514 WHERE `Entry`=1514 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=1531 WHERE `Entry`=1531 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=1888 WHERE `Entry`=1888 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=1889 WHERE `Entry`=1889 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=1913 WHERE `Entry`=1913 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=1914 WHERE `Entry`=1914 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=2108 WHERE `Entry`=2108 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=2267 WHERE `Entry`=2267 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=2354 WHERE `Entry`=2354 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=2452 WHERE `Entry`=2452 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=2573 WHERE `Entry`=2573 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=2574 WHERE `Entry`=2574 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=2586 WHERE `Entry`=2586 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=2588 WHERE `Entry`=2588 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=2605 WHERE `Entry`=2605 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=2748 WHERE `Entry`=2748 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=2755 WHERE `Entry`=2755 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=2931 WHERE `Entry`=2931 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3236 WHERE `Entry`=3236 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3241 WHERE `Entry`=3241 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3270 WHERE `Entry`=3270 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3279 WHERE `Entry`=3279 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3285 WHERE `Entry`=3285 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3295 WHERE `Entry`=3295 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3384 WHERE `Entry`=3384 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3395 WHERE `Entry`=3395 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3416 WHERE `Entry`=3416 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3445 WHERE `Entry`=3445 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3470 WHERE `Entry`=3470 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3471 WHERE `Entry`=3471 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3475 WHERE `Entry`=3475 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3476 WHERE `Entry`=3476 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3577 WHERE `Entry`=3577 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3578 WHERE `Entry`=3578 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3636 WHERE `Entry`=3636 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3637 WHERE `Entry`=3637 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3640 WHERE `Entry`=3640 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3653 WHERE `Entry`=3653 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3654 WHERE `Entry`=3654 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3655 WHERE `Entry`=3655 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3669 WHERE `Entry`=3669 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3670 WHERE `Entry`=3670 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3671 WHERE `Entry`=3671 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3673 WHERE `Entry`=3673 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3674 WHERE `Entry`=3674 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3712 WHERE `Entry`=3712 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3715 WHERE `Entry`=3715 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3873 WHERE `Entry`=3873 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3873 WHERE `Entry`=3873 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=3875 WHERE `Entry`=3875 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3875 WHERE `Entry`=3875 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=3877 WHERE `Entry`=3877 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=3877 WHERE `Entry`=3877 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=3986 WHERE `Entry`=3986 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=4016 WHERE `Entry`=4016 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=4017 WHERE `Entry`=4017 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=4018 WHERE `Entry`=4018 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=4019 WHERE `Entry`=4019 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=4067 WHERE `Entry`=4067 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=4278 WHERE `Entry`=4278 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=4278 WHERE `Entry`=4278 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=4380 WHERE `Entry`=4380 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=4421 WHERE `Entry`=4421 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=4847 WHERE `Entry`=4847 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=4848 WHERE `Entry`=4848 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=4849 WHERE `Entry`=4849 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=4854 WHERE `Entry`=4854 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5048 WHERE `Entry`=5048 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5053 WHERE `Entry`=5053 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5056 WHERE `Entry`=5056 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5755 WHERE `Entry`=5755 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5756 WHERE `Entry`=5756 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5761 WHERE `Entry`=5761 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5762 WHERE `Entry`=5762 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5763 WHERE `Entry`=5763 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5775 WHERE `Entry`=5775 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5828 WHERE `Entry`=5828 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5830 WHERE `Entry`=5830 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5831 WHERE `Entry`=5831 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5835 WHERE `Entry`=5835 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5836 WHERE `Entry`=5836 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5837 WHERE `Entry`=5837 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5841 WHERE `Entry`=5841 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=5842 WHERE `Entry`=5842 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6206 WHERE `Entry`=6206 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6207 WHERE `Entry`=6207 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6211 WHERE `Entry`=6211 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6212 WHERE `Entry`=6212 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6218 WHERE `Entry`=6218 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6219 WHERE `Entry`=6219 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6220 WHERE `Entry`=6220 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6222 WHERE `Entry`=6222 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6223 WHERE `Entry`=6223 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6224 WHERE `Entry`=6224 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6225 WHERE `Entry`=6225 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6226 WHERE `Entry`=6226 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6227 WHERE `Entry`=6227 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6229 WHERE `Entry`=6229 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6230 WHERE `Entry`=6230 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6232 WHERE `Entry`=6232 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6233 WHERE `Entry`=6233 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6234 WHERE `Entry`=6234 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6235 WHERE `Entry`=6235 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6329 WHERE `Entry`=6329 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6556 WHERE `Entry`=6556 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6582 WHERE `Entry`=6582 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6585 WHERE `Entry`=6585 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=6606 WHERE `Entry`=6606 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7030 WHERE `Entry`=7030 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7246 WHERE `Entry`=7246 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7247 WHERE `Entry`=7247 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7267 WHERE `Entry`=7267 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7272 WHERE `Entry`=7272 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7273 WHERE `Entry`=7273 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7274 WHERE `Entry`=7274 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7276 WHERE `Entry`=7276 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7286 WHERE `Entry`=7286 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7288 WHERE `Entry`=7288 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7290 WHERE `Entry`=7290 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7603 WHERE `Entry`=7603 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7604 WHERE `Entry`=7604 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7795 WHERE `Entry`=7795 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7796 WHERE `Entry`=7796 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7797 WHERE `Entry`=7797 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=7800 WHERE `Entry`=7800 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8127 WHERE `Entry`=8127 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8278 WHERE `Entry`=8278 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8391 WHERE `Entry`=8391 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8400 WHERE `Entry`=8400 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8886 WHERE `Entry`=8886 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8891 WHERE `Entry`=8889 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8891 WHERE `Entry`=8890 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8891 WHERE `Entry`=8891 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8892 WHERE `Entry`=8892 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8893 WHERE `Entry`=8893 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8894 WHERE `Entry`=8894 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8895 WHERE `Entry`=8895 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8896 WHERE `Entry`=8896 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8897 WHERE `Entry`=8897 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8898 WHERE `Entry`=8898 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8899 WHERE `Entry`=8899 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8900 WHERE `Entry`=8900 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8902 WHERE `Entry`=8902 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8903 WHERE `Entry`=8903 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8904 WHERE `Entry`=8904 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8905 WHERE `Entry`=8905 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8906 WHERE `Entry`=8906 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8907 WHERE `Entry`=8907 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8908 WHERE `Entry`=8908 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8909 WHERE `Entry`=8909 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8910 WHERE `Entry`=8910 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8911 WHERE `Entry`=8911 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8923 WHERE `Entry`=8923 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8983 WHERE `Entry`=8983 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9016 WHERE `Entry`=9016 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9017 WHERE `Entry`=9017 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9019 WHERE `Entry`=9019 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9024 WHERE `Entry`=9024 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9025 WHERE `Entry`=9025 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9033 WHERE `Entry`=9033 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9043 WHERE `Entry`=9043 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9044 WHERE `Entry`=9044 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9045 WHERE `Entry`=9045 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9056 WHERE `Entry`=9056 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9097 WHERE `Entry`=9097 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9098 WHERE `Entry`=9098 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9156 WHERE `Entry`=9156 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9196 WHERE `Entry`=9196 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9197 WHERE `Entry`=9197 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9198 WHERE `Entry`=9198 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9199 WHERE `Entry`=9199 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9200 WHERE `Entry`=9200 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9201 WHERE `Entry`=9201 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9216 WHERE `Entry`=9216 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9217 WHERE `Entry`=9217 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9219 WHERE `Entry`=9219 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9236 WHERE `Entry`=9236 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9257 WHERE `Entry`=9257 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9258 WHERE `Entry`=9258 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9259 WHERE `Entry`=9259 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9260 WHERE `Entry`=9260 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9261 WHERE `Entry`=9261 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9262 WHERE `Entry`=9262 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9263 WHERE `Entry`=9263 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9264 WHERE `Entry`=9264 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9336 WHERE `Entry`=9336 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9456 WHERE `Entry`=9456 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9476 WHERE `Entry`=9476 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9537 WHERE `Entry`=9537 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9541 WHERE `Entry`=9541 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9543 WHERE `Entry`=9543 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9545 WHERE `Entry`=9545 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9547 WHERE `Entry`=9547 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9554 WHERE `Entry`=9554 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9568 WHERE `Entry`=9568 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9583 WHERE `Entry`=9583 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9680 WHERE `Entry`=9680 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9692 WHERE `Entry`=9692 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9693 WHERE `Entry`=9693 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9716 WHERE `Entry`=9716 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9717 WHERE `Entry`=9717 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9736 WHERE `Entry`=9736 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=9938 WHERE `Entry`=9938 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10043 WHERE `Entry`=10043 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=8929 WHERE `Entry`=10076 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10081 WHERE `Entry`=10081 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10184 WHERE `Entry`=10184 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10184 WHERE `Entry`=10184 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=10381 WHERE `Entry`=10381 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10382 WHERE `Entry`=10382 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10405 WHERE `Entry`=10405 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10406 WHERE `Entry`=10406 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10407 WHERE `Entry`=10407 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10412 WHERE `Entry`=10412 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10413 WHERE `Entry`=10413 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10414 WHERE `Entry`=10414 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10416 WHERE `Entry`=10416 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10417 WHERE `Entry`=10417 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10435 WHERE `Entry`=10435 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10436 WHERE `Entry`=10436 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10437 WHERE `Entry`=10437 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10439 WHERE `Entry`=10439 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10463 WHERE `Entry`=10463 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10464 WHERE `Entry`=10464 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10516 WHERE `Entry`=10516 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10558 WHERE `Entry`=10558 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=10808 WHERE `Entry`=10808 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11058 WHERE `Entry`=11058 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11120 WHERE `Entry`=11120 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11121 WHERE `Entry`=11121 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11143 WHERE `Entry`=11143 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11441 WHERE `Entry`=11441 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11444 WHERE `Entry`=11444 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11451 WHERE `Entry`=11451 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11452 WHERE `Entry`=11452 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11453 WHERE `Entry`=11453 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11454 WHERE `Entry`=11454 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11455 WHERE `Entry`=11455 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11456 WHERE `Entry`=11456 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11457 WHERE `Entry`=11457 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11583 WHERE `Entry`=11583 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11658 WHERE `Entry`=11658 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11659 WHERE `Entry`=11659 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11661 WHERE `Entry`=11661 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11662 WHERE `Entry`=11662 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11663 WHERE `Entry`=11663 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11664 WHERE `Entry`=11664 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11665 WHERE `Entry`=11665 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11666 WHERE `Entry`=11666 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11668 WHERE `Entry`=11668 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11673 WHERE `Entry`=11673 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11790 WHERE `Entry`=11790 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11791 WHERE `Entry`=11791 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11792 WHERE `Entry`=11792 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11793 WHERE `Entry`=11793 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11794 WHERE `Entry`=11794 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11980 WHERE `Entry`=11980 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11982 WHERE `Entry`=11982 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=11988 WHERE `Entry`=11988 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12017 WHERE `Entry`=12017 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12056 WHERE `Entry`=12056 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12057 WHERE `Entry`=12057 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12076 WHERE `Entry`=12076 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12098 WHERE `Entry`=12098 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12100 WHERE `Entry`=12100 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12101 WHERE `Entry`=12101 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12118 WHERE `Entry`=12118 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12119 WHERE `Entry`=12119 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12159 WHERE `Entry`=12159 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12201 WHERE `Entry`=12201 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12203 WHERE `Entry`=12203 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12206 WHERE `Entry`=12206 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12207 WHERE `Entry`=12207 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12216 WHERE `Entry`=12216 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12218 WHERE `Entry`=12218 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12219 WHERE `Entry`=12219 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12220 WHERE `Entry`=12220 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12221 WHERE `Entry`=12221 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12222 WHERE `Entry`=12222 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12223 WHERE `Entry`=12223 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12224 WHERE `Entry`=12224 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12225 WHERE `Entry`=12225 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12236 WHERE `Entry`=12236 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12237 WHERE `Entry`=12237 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12242 WHERE `Entry`=12242 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12243 WHERE `Entry`=12243 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12258 WHERE `Entry`=12258 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12259 WHERE `Entry`=12259 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12261 WHERE `Entry`=12261 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12264 WHERE `Entry`=12264 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12463 WHERE `Entry`=12463 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12464 WHERE `Entry`=12464 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12465 WHERE `Entry`=12465 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12467 WHERE `Entry`=12467 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=12468 WHERE `Entry`=12468 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=13280 WHERE `Entry`=13280 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=13282 WHERE `Entry`=13282 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=13596 WHERE `Entry`=13596 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=13601 WHERE `Entry`=13601 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=14221 WHERE `Entry`=14221 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=14266 WHERE `Entry`=14266 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=14267 WHERE `Entry`=14267 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=14276 WHERE `Entry`=14276 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=14327 WHERE `Entry`=14327 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=14354 WHERE `Entry`=14354 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=14430 WHERE `Entry`=14430 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=14488 WHERE `Entry`=14488 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=14748 WHERE `Entry`=14748 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=15408 WHERE `Entry`=15408 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=15689 WHERE `Entry`=15689 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=16173 WHERE `Entry`=16173 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=16174 WHERE `Entry`=16174 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=16175 WHERE `Entry`=16175 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=16176 WHERE `Entry`=16176 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=16177 WHERE `Entry`=16177 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=16178 WHERE `Entry`=16178 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=16245 WHERE `Entry`=16245 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=16358 WHERE `Entry`=16358 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=16506 WHERE `Entry`=16506 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=16506 WHERE `Entry`=16506 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=16506 WHERE `Entry`=16506 AND `DifficultyID`=3;
UPDATE `creature_template_difficulty` SET `LootID`=16524 WHERE `Entry`=16524 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=16939 WHERE `Entry`=16939 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17034 WHERE `Entry`=17034 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17039 WHERE `Entry`=17039 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17102 WHERE `Entry`=17102 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17186 WHERE `Entry`=17186 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17187 WHERE `Entry`=17187 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17188 WHERE `Entry`=17188 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17225 WHERE `Entry`=17225 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17328 WHERE `Entry`=17328 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17329 WHERE `Entry`=17329 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17330 WHERE `Entry`=17330 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17334 WHERE `Entry`=17334 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17336 WHERE `Entry`=17336 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17344 WHERE `Entry`=17344 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17348 WHERE `Entry`=17348 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17358 WHERE `Entry`=17358 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17536 WHERE `Entry`=17536 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17604 WHERE `Entry`=17604 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17606 WHERE `Entry`=17606 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17607 WHERE `Entry`=17607 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17608 WHERE `Entry`=17608 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17609 WHERE `Entry`=17609 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17661 WHERE `Entry`=17661 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17714 WHERE `Entry`=17714 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17767 WHERE `Entry`=17767 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17840 WHERE `Entry`=17840 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=17952 WHERE `Entry`=17952 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=18096 WHERE `Entry`=18096 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=18154 WHERE `Entry`=18154 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=18159 WHERE `Entry`=18159 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=18170 WHERE `Entry`=18170 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=18171 WHERE `Entry`=18171 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=18172 WHERE `Entry`=18172 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=18182 WHERE `Entry`=18182 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=18423 WHERE `Entry`=18423 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=18648 WHERE `Entry`=18648 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=18678 WHERE `Entry`=18678 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=18697 WHERE `Entry`=18697 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=18982 WHERE `Entry`=18982 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=19055 WHERE `Entry`=19055 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=19493 WHERE `Entry`=19493 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=20021 WHERE `Entry`=20021 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=20145 WHERE `Entry`=20145 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=20427 WHERE `Entry`=20427 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=20619 WHERE `Entry`=20619 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=20854 WHERE `Entry`=20854 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=21104 WHERE `Entry`=21148 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=21223 WHERE `Entry`=21223 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=21287 WHERE `Entry`=21287 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=21319 WHERE `Entry`=21319 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=21409 WHERE `Entry`=21409 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=21767 WHERE `Entry`=21767 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=21784 WHERE `Entry`=21784 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=21801 WHERE `Entry`=21801 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=21815 WHERE `Entry`=21815 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=22038 WHERE `Entry`=22038 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=22076 WHERE `Entry`=22076 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=22275 WHERE `Entry`=22275 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=22374 WHERE `Entry`=22374 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=22466 WHERE `Entry`=22466 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=22482 WHERE `Entry`=22482 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23653 WHERE `Entry`=23653 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23654 WHERE `Entry`=23654 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23655 WHERE `Entry`=23655 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23656 WHERE `Entry`=23656 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23657 WHERE `Entry`=23657 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23672 WHERE `Entry`=23672 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23673 WHERE `Entry`=23673 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23674 WHERE `Entry`=23674 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23675 WHERE `Entry`=23675 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23676 WHERE `Entry`=23676 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23680 WHERE `Entry`=23680 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23682 WHERE `Entry`=23682 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23688 WHERE `Entry`=23688 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23689 WHERE `Entry`=23689 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23711 WHERE `Entry`=23711 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23871 WHERE `Entry`=23871 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23931 WHERE `Entry`=23931 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23940 WHERE `Entry`=23940 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23980 WHERE `Entry`=23980 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=23993 WHERE `Entry`=23993 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24015 WHERE `Entry`=24015 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24016 WHERE `Entry`=24016 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24018 WHERE `Entry`=24018 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24029 WHERE `Entry`=24029 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24044 WHERE `Entry`=24044 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24083 WHERE `Entry`=24083 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24084 WHERE `Entry`=24084 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24116 WHERE `Entry`=24116 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24160 WHERE `Entry`=24160 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24161 WHERE `Entry`=24161 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24162 WHERE `Entry`=24162 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24206 WHERE `Entry`=24206 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24213 WHERE `Entry`=24213 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24214 WHERE `Entry`=24214 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24215 WHERE `Entry`=24215 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24216 WHERE `Entry`=24216 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24229 WHERE `Entry`=24229 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24238 WHERE `Entry`=24238 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24239 WHERE `Entry`=24239 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24271 WHERE `Entry`=24271 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24285 WHERE `Entry`=24285 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24334 WHERE `Entry`=24334 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24518 WHERE `Entry`=24518 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24546 WHERE `Entry`=24546 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24547 WHERE `Entry`=24547 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24633 WHERE `Entry`=24633 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24635 WHERE `Entry`=24635 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24644 WHERE `Entry`=24644 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24664 WHERE `Entry`=24664 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24673 WHERE `Entry`=24673 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24681 WHERE `Entry`=24681 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24744 WHERE `Entry`=24744 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24785 WHERE `Entry`=24785 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24789 WHERE `Entry`=24789 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24790 WHERE `Entry`=24790 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24871 WHERE `Entry`=24871 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24872 WHERE `Entry`=24872 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24899 WHERE `Entry`=24899 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24920 WHERE `Entry`=24920 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24922 WHERE `Entry`=24922 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24960 WHERE `Entry`=24960 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=24960 WHERE `Entry`=24966 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=25026 WHERE `Entry`=25026 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=25060 WHERE `Entry`=25060 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=25073 WHERE `Entry`=25073 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=25224 WHERE `Entry`=25224 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=25599 WHERE `Entry`=25599 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=25834 WHERE `Entry`=25834 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26225 WHERE `Entry`=26225 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26232 WHERE `Entry`=26232 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26283 WHERE `Entry`=26283 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26316 WHERE `Entry`=26316 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26336 WHERE `Entry`=26336 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26343 WHERE `Entry`=26343 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26344 WHERE `Entry`=26344 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26366 WHERE `Entry`=26366 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26434 WHERE `Entry`=26434 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26446 WHERE `Entry`=26446 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26461 WHERE `Entry`=26461 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26467 WHERE `Entry`=26467 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26492 WHERE `Entry`=26492 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26493 WHERE `Entry`=26493 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26555 WHERE `Entry`=26555 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26621 WHERE `Entry`=26621 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26623 WHERE `Entry`=26623 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26635 WHERE `Entry`=26635 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26636 WHERE `Entry`=26636 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26637 WHERE `Entry`=26637 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26638 WHERE `Entry`=26638 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26658 WHERE `Entry`=26658 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26663 WHERE `Entry`=26663 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26669 WHERE `Entry`=26669 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26670 WHERE `Entry`=26670 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26681 WHERE `Entry`=26681 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26690 WHERE `Entry`=26690 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26690 WHERE `Entry`=26690 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `LootID`=26691 WHERE `Entry`=26691 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26691 WHERE `Entry`=26691 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `LootID`=30819 WHERE `Entry`=26692 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30819 WHERE `Entry`=26692 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `LootID`=26694 WHERE `Entry`=26694 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26696 WHERE `Entry`=26696 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26769 WHERE `Entry`=26769 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26770 WHERE `Entry`=26770 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26771 WHERE `Entry`=26771 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26815 WHERE `Entry`=26815 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26830 WHERE `Entry`=26830 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=26858 WHERE `Entry`=26858 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27002 WHERE `Entry`=27002 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27206 WHERE `Entry`=27206 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27249 WHERE `Entry`=27249 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27254 WHERE `Entry`=27254 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27259 WHERE `Entry`=27259 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27260 WHERE `Entry`=27260 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27270 WHERE `Entry`=27270 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27283 WHERE `Entry`=27283 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27284 WHERE `Entry`=27284 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27286 WHERE `Entry`=27286 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27287 WHERE `Entry`=27287 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27288 WHERE `Entry`=27288 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27330 WHERE `Entry`=27330 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27332 WHERE `Entry`=27332 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27333 WHERE `Entry`=27333 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27370 WHERE `Entry`=27370 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27401 WHERE `Entry`=27401 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27410 WHERE `Entry`=27410 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27483 WHERE `Entry`=27483 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27533 WHERE `Entry`=27533 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27534 WHERE `Entry`=27534 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27551 WHERE `Entry`=27551 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27552 WHERE `Entry`=27552 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27615 WHERE `Entry`=27615 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31561 WHERE `Entry`=27656 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27729 WHERE `Entry`=27729 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27734 WHERE `Entry`=27734 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27736 WHERE `Entry`=27736 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27797 WHERE `Entry`=27797 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27799 WHERE `Entry`=27799 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27800 WHERE `Entry`=27800 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27835 WHERE `Entry`=27835 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27836 WHERE `Entry`=27836 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27871 WHERE `Entry`=27871 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27926 WHERE `Entry`=27926 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27927 WHERE `Entry`=27927 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=27975 WHERE `Entry`=27975 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28001 WHERE `Entry`=28001 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28004 WHERE `Entry`=28004 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28022 WHERE `Entry`=28022 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28023 WHERE `Entry`=28023 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28025 WHERE `Entry`=28025 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28026 WHERE `Entry`=28026 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28027 WHERE `Entry`=28027 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28069 WHERE `Entry`=28069 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28076 WHERE `Entry`=28076 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28077 WHERE `Entry`=28077 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28078 WHERE `Entry`=28078 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28079 WHERE `Entry`=28079 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28082 WHERE `Entry`=28082 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28083 WHERE `Entry`=28083 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28085 WHERE `Entry`=28085 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28086 WHERE `Entry`=28086 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28087 WHERE `Entry`=28087 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28095 WHERE `Entry`=28095 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28096 WHERE `Entry`=28096 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28097 WHERE `Entry`=28097 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28098 WHERE `Entry`=28098 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28111 WHERE `Entry`=28111 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28112 WHERE `Entry`=28112 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28118 WHERE `Entry`=28118 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28123 WHERE `Entry`=28123 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28124 WHERE `Entry`=28124 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28129 WHERE `Entry`=28129 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28132 WHERE `Entry`=28132 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28138 WHERE `Entry`=28138 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28158 WHERE `Entry`=28158 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28186 WHERE `Entry`=28186 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28188 WHERE `Entry`=28188 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28199 WHERE `Entry`=28199 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28201 WHERE `Entry`=28201 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28213 WHERE `Entry`=28213 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28221 WHERE `Entry`=28221 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28233 WHERE `Entry`=28233 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28246 WHERE `Entry`=28246 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28249 WHERE `Entry`=28249 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28255 WHERE `Entry`=28255 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28257 WHERE `Entry`=28257 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28258 WHERE `Entry`=28258 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28268 WHERE `Entry`=28268 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28288 WHERE `Entry`=28288 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28297 WHERE `Entry`=28297 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28317 WHERE `Entry`=28317 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28323 WHERE `Entry`=28323 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28325 WHERE `Entry`=28325 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28373 WHERE `Entry`=28373 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28381 WHERE `Entry`=28381 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28402 WHERE `Entry`=28402 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28403 WHERE `Entry`=28403 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28411 WHERE `Entry`=28411 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28412 WHERE `Entry`=28412 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28417 WHERE `Entry`=28417 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28418 WHERE `Entry`=28418 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28419 WHERE `Entry`=28419 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28442 WHERE `Entry`=28442 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28443 WHERE `Entry`=28443 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28538 WHERE `Entry`=28538 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28546 WHERE `Entry`=28546 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28575 WHERE `Entry`=28575 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28584 WHERE `Entry`=28584 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28597 WHERE `Entry`=28597 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28601 WHERE `Entry`=28601 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28603 WHERE `Entry`=28603 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28641 WHERE `Entry`=28641 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28659 WHERE `Entry`=28659 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28669 WHERE `Entry`=28669 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28684 WHERE `Entry`=28684 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28750 WHERE `Entry`=28750 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28759 WHERE `Entry`=28759 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28779 WHERE `Entry`=28779 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28784 WHERE `Entry`=28784 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28803 WHERE `Entry`=28803 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28826 WHERE `Entry`=28826 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28840 WHERE `Entry`=28840 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28843 WHERE `Entry`=28843 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28847 WHERE `Entry`=28847 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28851 WHERE `Entry`=28851 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28858 WHERE `Entry`=28858 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28860 WHERE `Entry`=28860 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28862 WHERE `Entry`=28862 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28877 WHERE `Entry`=28877 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28882 WHERE `Entry`=28882 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28902 WHERE `Entry`=28902 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28916 WHERE `Entry`=28916 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28917 WHERE `Entry`=28917 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28918 WHERE `Entry`=28918 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28923 WHERE `Entry`=28923 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=28931 WHERE `Entry`=28931 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29013 WHERE `Entry`=29013 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29044 WHERE `Entry`=29044 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29076 WHERE `Entry`=29076 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31591 WHERE `Entry`=29117 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31591 WHERE `Entry`=29117 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `LootID`=31596 WHERE `Entry`=29118 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31596 WHERE `Entry`=29118 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `LootID`=29120 WHERE `Entry`=29120 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29124 WHERE `Entry`=29124 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29128 WHERE `Entry`=29128 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29133 WHERE `Entry`=29133 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31599 WHERE `Entry`=29216 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31599 WHERE `Entry`=29216 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `LootID`=31607 WHERE `Entry`=29217 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31607 WHERE `Entry`=29217 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `LootID`=29306 WHERE `Entry`=29306 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29329 WHERE `Entry`=29329 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29330 WHERE `Entry`=29330 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29331 WHERE `Entry`=29331 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29333 WHERE `Entry`=29333 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29334 WHERE `Entry`=29334 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31609 WHERE `Entry`=29335 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31609 WHERE `Entry`=29335 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `LootID`=29338 WHERE `Entry`=29338 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29369 WHERE `Entry`=29369 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29370 WHERE `Entry`=29370 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29374 WHERE `Entry`=29374 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29449 WHERE `Entry`=29449 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29450 WHERE `Entry`=29450 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29451 WHERE `Entry`=29451 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29453 WHERE `Entry`=29453 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29461 WHERE `Entry`=29461 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29486 WHERE `Entry`=29486 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29487 WHERE `Entry`=29487 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29489 WHERE `Entry`=29489 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29490 WHERE `Entry`=29490 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29504 WHERE `Entry`=29504 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29518 WHERE `Entry`=29518 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29569 WHERE `Entry`=29569 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29570 WHERE `Entry`=29570 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29573 WHERE `Entry`=29573 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29590 WHERE `Entry`=29590 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29605 WHERE `Entry`=29605 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29652 WHERE `Entry`=29652 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29664 WHERE `Entry`=29664 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29695 WHERE `Entry`=29695 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29724 WHERE `Entry`=29724 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29755 WHERE `Entry`=29755 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29775 WHERE `Entry`=29775 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29885 WHERE `Entry`=29885 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=29915 WHERE `Entry`=29915 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30037 WHERE `Entry`=30037 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30040 WHERE `Entry`=30040 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30046 WHERE `Entry`=30046 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30147 WHERE `Entry`=30147 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30148 WHERE `Entry`=30148 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30160 WHERE `Entry`=30160 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30164 WHERE `Entry`=30164 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30184 WHERE `Entry`=30184 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30202 WHERE `Entry`=30202 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30205 WHERE `Entry`=30205 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30206 WHERE `Entry`=30206 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30208 WHERE `Entry`=30208 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30222 WHERE `Entry`=30222 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30250 WHERE `Entry`=30250 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30260 WHERE `Entry`=30260 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30276 WHERE `Entry`=30276 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30277 WHERE `Entry`=30277 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30278 WHERE `Entry`=30278 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30283 WHERE `Entry`=30283 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30284 WHERE `Entry`=30284 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30286 WHERE `Entry`=30286 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30287 WHERE `Entry`=30287 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30291 WHERE `Entry`=30291 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30325 WHERE `Entry`=30325 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30333 WHERE `Entry`=30333 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30340 WHERE `Entry`=30340 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30387 WHERE `Entry`=30387 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30409 WHERE `Entry`=30409 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30422 WHERE `Entry`=30422 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30448 WHERE `Entry`=30448 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30482 WHERE `Entry`=30482 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30541 WHERE `Entry`=30541 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30543 WHERE `Entry`=30543 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30597 WHERE `Entry`=30597 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30689 WHERE `Entry`=30689 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30696 WHERE `Entry`=30696 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30701 WHERE `Entry`=30701 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30725 WHERE `Entry`=30725 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30746 WHERE `Entry`=30746 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30751 WHERE `Entry`=30751 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30953 WHERE `Entry`=30953 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31039 WHERE `Entry`=31039 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31040 WHERE `Entry`=31040 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31104 WHERE `Entry`=31104 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31159 WHERE `Entry`=31159 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31226 WHERE `Entry`=31226 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31320 WHERE `Entry`=31320 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=30921 WHERE `Entry`=31321 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31322 WHERE `Entry`=31322 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31323 WHERE `Entry`=31323 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31399 WHERE `Entry`=31399 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31692 WHERE `Entry`=31692 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31693 WHERE `Entry`=31693 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31718 WHERE `Entry`=31718 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31746 WHERE `Entry`=31746 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31798 WHERE `Entry`=31798 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=31847 WHERE `Entry`=31847 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32257 WHERE `Entry`=32257 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32259 WHERE `Entry`=32259 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32262 WHERE `Entry`=32262 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32268 WHERE `Entry`=32268 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32276 WHERE `Entry`=32276 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32279 WHERE `Entry`=32279 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32284 WHERE `Entry`=32284 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32289 WHERE `Entry`=32289 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32290 WHERE `Entry`=32290 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32297 WHERE `Entry`=32297 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32349 WHERE `Entry`=32349 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32482 WHERE `Entry`=32482 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32501 WHERE `Entry`=32501 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32505 WHERE `Entry`=32505 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32507 WHERE `Entry`=32507 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=32770 WHERE `Entry`=32770 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=33288 WHERE `Entry`=33288 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=34206 WHERE `Entry`=34206 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=34545 WHERE `Entry`=34545 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=34747 WHERE `Entry`=34747 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=34750 WHERE `Entry`=34750 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=34797 WHERE `Entry`=34797 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=34829 WHERE `Entry`=34829 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=34969 WHERE `Entry`=34969 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=35113 WHERE `Entry`=35113 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=35558 WHERE `Entry`=35558 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=36103 WHERE `Entry`=36103 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=36129 WHERE `Entry`=36129 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=36130 WHERE `Entry`=36130 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=36156 WHERE `Entry`=36156 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=36494 WHERE `Entry`=36494 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=36681 WHERE `Entry`=36681 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=36853 WHERE `Entry`=36853 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=36853 WHERE `Entry`=36853 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=38359 WHERE `Entry`=38359 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=38360 WHERE `Entry`=38360 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=38845 WHERE `Entry`=38845 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=38896 WHERE `Entry`=38896 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39141 WHERE `Entry`=39141 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39142 WHERE `Entry`=39142 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39143 WHERE `Entry`=39143 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39193 WHERE `Entry`=39193 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39354 WHERE `Entry`=39354 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39363 WHERE `Entry`=39363 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39370 WHERE `Entry`=39370 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39373 WHERE `Entry`=39373 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39373 WHERE `Entry`=39373 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=39426 WHERE `Entry`=39426 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39445 WHERE `Entry`=39445 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39619 WHERE `Entry`=39619 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39658 WHERE `Entry`=39658 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39844 WHERE `Entry`=39844 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39994 WHERE `Entry`=39994 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=39994 WHERE `Entry`=39994 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=40004 WHERE `Entry`=40004 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40004 WHERE `Entry`=40004 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=40021 WHERE `Entry`=40021 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40021 WHERE `Entry`=40021 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=40023 WHERE `Entry`=40023 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40033 WHERE `Entry`=40033 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40033 WHERE `Entry`=40033 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=40066 WHERE `Entry`=40066 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40107 WHERE `Entry`=40107 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40170 WHERE `Entry`=40170 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40170 WHERE `Entry`=40170 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=40229 WHERE `Entry`=40229 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40272 WHERE `Entry`=40272 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40272 WHERE `Entry`=40272 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=40273 WHERE `Entry`=40273 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40273 WHERE `Entry`=40273 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=40319 WHERE `Entry`=40319 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40319 WHERE `Entry`=40319 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=40403 WHERE `Entry`=40403 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40464 WHERE `Entry`=40464 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40709 WHERE `Entry`=40709 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40841 WHERE `Entry`=40841 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=40925 WHERE `Entry`=40925 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=41084 WHERE `Entry`=41084 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=41267 WHERE `Entry`=41267 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=41502 WHERE `Entry`=41502 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=41648 WHERE `Entry`=41648 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=42188 WHERE `Entry`=42188 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=42475 WHERE `Entry`=42475 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=42524 WHERE `Entry`=42524 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=42527 WHERE `Entry`=42527 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=42606 WHERE `Entry`=42606 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=42607 WHERE `Entry`=42607 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=42711 WHERE `Entry`=42711 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=42766 WHERE `Entry`=42766 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=42780 WHERE `Entry`=42780 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=42789 WHERE `Entry`=42789 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=42877 WHERE `Entry`=42877 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=43181 WHERE `Entry`=43181 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=43218 WHERE `Entry`=43218 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=43339 WHERE `Entry`=43339 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=43367 WHERE `Entry`=43367 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=43368 WHERE `Entry`=43368 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=43374 WHERE `Entry`=43374 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=43456 WHERE `Entry`=43456 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=43480 WHERE `Entry`=43480 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=43542 WHERE `Entry`=43542 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=43598 WHERE `Entry`=43598 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=43992 WHERE `Entry`=43992 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=44220 WHERE `Entry`=44220 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=44221 WHERE `Entry`=44221 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=44225 WHERE `Entry`=44225 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=44257 WHERE `Entry`=44257 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=44259 WHERE `Entry`=44259 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=44414 WHERE `Entry`=44414 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=44847 WHERE `Entry`=44847 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=44849 WHERE `Entry`=44849 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=44855 WHERE `Entry`=44855 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=45099 WHERE `Entry`=45099 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=45205 WHERE `Entry`=45205 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=45380 WHERE `Entry`=45380 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=45401 WHERE `Entry`=45401 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=45405 WHERE `Entry`=45405 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=45755 WHERE `Entry`=45755 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=45765 WHERE `Entry`=45765 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=45855 WHERE `Entry`=45855 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=45905 WHERE `Entry`=45905 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=45995 WHERE `Entry`=45995 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46017 WHERE `Entry`=46017 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46018 WHERE `Entry`=46018 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46041 WHERE `Entry`=46041 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46042 WHERE `Entry`=46042 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46098 WHERE `Entry`=46098 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46317 WHERE `Entry`=46317 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46340 WHERE `Entry`=46340 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46377 WHERE `Entry`=46377 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46507 WHERE `Entry`=46507 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46569 WHERE `Entry`=46569 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46582 WHERE `Entry`=46582 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46586 WHERE `Entry`=46586 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46587 WHERE `Entry`=46587 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46597 WHERE `Entry`=46597 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46630 WHERE `Entry`=46630 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46641 WHERE `Entry`=46641 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46643 WHERE `Entry`=46643 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46756 WHERE `Entry`=46756 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46910 WHERE `Entry`=46910 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46911 WHERE `Entry`=46911 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46964 WHERE `Entry`=46964 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=46964 WHERE `Entry`=46964 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=47032 WHERE `Entry`=47032 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47071 WHERE `Entry`=47071 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47081 WHERE `Entry`=47081 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47081 WHERE `Entry`=47081 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=47130 WHERE `Entry`=47130 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47131 WHERE `Entry`=47131 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47131 WHERE `Entry`=47131 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=47134 WHERE `Entry`=47134 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47134 WHERE `Entry`=47134 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=47135 WHERE `Entry`=47135 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47135 WHERE `Entry`=47135 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=47150 WHERE `Entry`=47150 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47150 WHERE `Entry`=47150 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=47151 WHERE `Entry`=47151 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47151 WHERE `Entry`=47151 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=47190 WHERE `Entry`=47190 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47202 WHERE `Entry`=47202 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47231 WHERE `Entry`=47231 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47231 WHERE `Entry`=47231 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=47232 WHERE `Entry`=47232 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47232 WHERE `Entry`=47232 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=47309 WHERE `Entry`=47309 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47310 WHERE `Entry`=47310 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47544 WHERE `Entry`=47544 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47591 WHERE `Entry`=47591 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47642 WHERE `Entry`=47642 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47720 WHERE `Entry`=47720 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47726 WHERE `Entry`=47726 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47803 WHERE `Entry`=47803 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=47982 WHERE `Entry`=47982 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=48080 WHERE `Entry`=48080 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=48239 WHERE `Entry`=48239 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=48418 WHERE `Entry`=48418 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=48418 WHERE `Entry`=48418 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=48419 WHERE `Entry`=48419 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=48419 WHERE `Entry`=48419 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=48420 WHERE `Entry`=48420 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=48420 WHERE `Entry`=48420 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=48421 WHERE `Entry`=48421 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=48421 WHERE `Entry`=48421 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=48521 WHERE `Entry`=48521 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=48521 WHERE `Entry`=48521 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=48522 WHERE `Entry`=48522 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=48522 WHERE `Entry`=48522 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=49214 WHERE `Entry`=49214 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=49816 WHERE `Entry`=49816 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=51193 WHERE `Entry`=51193 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=51672 WHERE `Entry`=51672 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=51675 WHERE `Entry`=51675 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=52148 WHERE `Entry`=52148 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=52148 WHERE `Entry`=52148 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=52219 WHERE `Entry`=52219 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=52356 WHERE `Entry`=52356 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=52357 WHERE `Entry`=52357 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=52409 WHERE `Entry`=52409 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=52409 WHERE `Entry`=52409 AND `DifficultyID`=2;
UPDATE `creature_template_difficulty` SET `LootID`=52503 WHERE `Entry`=52503 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=52504 WHERE `Entry`=52504 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=52791 WHERE `Entry`=52791 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=52794 WHERE `Entry`=52794 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=52816 WHERE `Entry`=52816 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=53152 WHERE `Entry`=53152 AND `DifficultyID`=0;
UPDATE `creature_template_difficulty` SET `LootID`=54631 WHERE `Entry`=54631 AND `DifficultyID`=1;
