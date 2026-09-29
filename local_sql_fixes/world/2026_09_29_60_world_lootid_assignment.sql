-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_60_world_lootid_assignment.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- ROADMAP ITEM 225 -- item 120's decided work. Decision d9 (2026-09-29):
--   "Assign LootID where a difficulty loot table exists"
-- Item 225: "assign LootID where the creature's difficulty already carries a
-- creature_loot_template, report the rows with no table anywhere instead of
-- inventing them".
--
-- ===========================================================================
-- SCHEMA FACTS (read-only against the live world DB, 2026-09-29)
-- ===========================================================================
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
-- may hold under that creature's entry.
--
-- creature_loot_template carries NO DifficultyID --
--   Field         Type          Null  Key  Default
--   Entry         int unsigned  NO    MUL  0     <- the LootID, not the creature
--   ItemType      tinyint       NO         0
--   Item          int unsigned  NO         0
--   Chance / QuestRequired / LootMode / GroupId / MinCount / MaxCount / Comment
-- so one table is shared by every difficulty row that points at it. The DB's own
-- convention is that a creature's own table is keyed by its entry: of the 12 055
-- creature_template_difficulty rows with LootID <> 0, 10 775 have LootID = Entry.
--
-- The client's per-creature QuestItem list (the other side of item 120):
--   creature_questitem: CreatureEntry, DifficultyID, Idx (PRI), ItemId.
--
-- ===========================================================================
-- HOUSE PATTERN FOLLOWED
-- ===========================================================================
-- * 2026_09_27_04_world_creature_questitem_only_loot_rows.sql -- item 120's 287
--   (item, quest) rows; its header defines this defect class and the "B" family
--   (every carrier has ctd.LootID = 0) that item 225 owns.
-- * 2026_09_27_14_world_azure_vault_boss_loot.sql -- the precedent for writing
--   LootID: "Every difficulty row of the entry is written", guarded with
--   `AND LootID <> Entry`. This file does the same at creature scope and guards
--   every statement with `AND LootID = 0`, so a re-run touches nothing and no row
--   that already points somewhere is overwritten.
--
-- ===========================================================================
-- THE DEFECT AND THE ENUMERATION (live world DB, 2026-09-29)
-- ===========================================================================
-- A creature named in creature_questitem whose difficulty row has LootID = 0 has
-- no loot at that difficulty, even when creature_loot_template already holds a
-- table keyed by the creature's own entry (or by the LootID one of its other
-- difficulties uses). Assigning the LootID makes that existing table reachable.
-- Nothing is authored and no creature whose table exists nowhere is touched.
--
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
--       ON d.Entry = cq.CreatureEntry AND d.DifficultyID = cq.DifficultyID
--    WHERE d.LootID = 0 GROUP BY 1, 2) x;
--     -> 36 373
--
-- ===========================================================================
-- WHAT THIS FILE ASSIGNS (935 pairs / 980 rows)
-- ===========================================================================
-- 1. THE CREATURE'S OWN TABLE EXISTS -- 904 creatures, 922 pairs, 961 rows.
--    creature_loot_template has rows with Entry = the creature's own entry and no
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
--    The creature's other difficulty already carries a table and no table is
--    keyed by the creature's entry, so the deficient difficulty gets that LootID
--    (statements 2-13). Targets: 8891 (8889, 8890), 8929 (10076), 21104 (21148),
--    24960 (24966), 30819 (26692), 31561 (27656), 31591 (29117), 31596 (29118),
--    31599 (29216), 31607 (29217), 31609 (29335), 30921 (31321).
--
-- ===========================================================================
-- WHAT THIS FILE DELIBERATELY DOES NOT TOUCH
-- ===========================================================================
-- * 16 pairs / 16 creatures with NO table anywhere: no table is keyed by the
--   creature's entry and its other difficulties point at two or more different
--   LootIDs, so there is no single table to make reachable. Reported, not
--   assigned: 15978, 16017, 16018, 16020, 16021, 16022, 16034, 16154, 16163,
--   16165, 16167, 16193, 16244, 16447, 30071, 30083.
-- * 35 422 pairs / 25 871 creatures whose difficulty has LootID = 0 and no
--   creature_loot_template anywhere for them (neither by the creature's entry nor
--   by any difficulty's LootID). These want loot authored, not a pointer: they are
--   the world-wide trash class declined at item 154 (d17/r14), and they have the
--   shape of item 120's family-B rows (a quest item the client declares on a
--   creature that carries no table). None is invented here. Reported with them:
--   2 978 distinct items and 2 766 (item, quest) pairs reached through a
--   quest_objectives Type = 1 objective. (Item 120's own stored numbers for its
--   family -- 2 183 items, 2 218 pairs, 26 808 creatures -- come from its ledger's
--   enumeration, which resolved every reachable reference_loot_template level and
--   a wider item-source set; this file's counts are measured directly with the
--   queries in this header and do not restate them.)
-- * Any row that already has LootID <> 0: every statement is guarded, so an
--   earlier assignment (TDB's or another file's) is never overwritten.
--
-- ===========================================================================
-- ID ORDERING
-- ===========================================================================
-- The newest row already in world.updates is
--   2026_09_29_40_world_quest_starter_npcflags.sql
-- (SELECT name FROM updates ORDER BY name DESC LIMIT 1; 9560 rows in the table).
-- This file's id, 2026_09_29_60, is newer than that row and newer than the
-- on-disk 2026_09_29_50_world_cosmetic_barrier_stalker.sql, so the boot updater
-- applies it after both. It is not applied by hand and no container is restarted;
-- the live stack picks it up at its next worldserver boot.
-- ===========================================================================

-- ---------------------------------------------------------------------------
-- 1. The creature's own table exists (Entry = the creature's entry).
--    904 entries, 961 creature_template_difficulty rows with LootID = 0.
-- ---------------------------------------------------------------------------
UPDATE `creature_template_difficulty`
   SET `LootID` = `Entry`
 WHERE `Entry` IN
       (636,657,808,1165,1167,1514,1531,1888,1889,1913,1914,2108,2267,2354,2452,2573,2574,2586,2588,2605,
         2748,2755,2931,3236,3241,3270,3279,3285,3295,3384,3395,3416,3445,3470,3471,3475,3476,3577,3578,3636,
         3637,3640,3653,3654,3655,3669,3670,3671,3673,3674,3712,3715,3873,3875,3877,3986,4016,4017,4018,4019,
         4067,4278,4380,4421,4847,4848,4849,4854,5048,5053,5056,5755,5756,5761,5762,5763,5775,5828,5830,5831,
         5835,5836,5837,5841,5842,6206,6207,6211,6212,6218,6219,6220,6222,6223,6224,6225,6226,6227,6229,6230,
         6232,6233,6234,6235,6329,6556,6582,6585,6606,7030,7246,7247,7267,7272,7273,7274,7276,7286,7288,7290,
         7603,7604,7795,7796,7797,7800,8127,8278,8391,8400,8886,8891,8892,8893,8894,8895,8896,8897,8898,8899,
         8900,8902,8903,8904,8905,8906,8907,8908,8909,8910,8911,8923,8983,9016,9017,9019,9024,9025,9033,9043,
         9044,9045,9056,9097,9098,9156,9196,9197,9198,9199,9200,9201,9216,9217,9219,9236,9257,9258,9259,9260,
         9261,9262,9263,9264,9336,9456,9476,9537,9541,9543,9545,9547,9554,9568,9583,9680,9692,9693,9716,9717,
         9736,9938,10043,10081,10184,10381,10382,10405,10406,10407,10412,10413,10414,10416,10417,10435,10436,10437,10439,10463,
         10464,10516,10558,10808,11058,11120,11121,11143,11441,11444,11451,11452,11453,11454,11455,11456,11457,11583,11658,11659,
         11661,11662,11663,11664,11665,11666,11668,11673,11790,11791,11792,11793,11794,11980,11982,11988,12017,12056,12057,12076,
         12098,12100,12101,12118,12119,12159,12201,12203,12206,12207,12216,12218,12219,12220,12221,12222,12223,12224,12225,12236,
         12237,12242,12243,12258,12259,12261,12264,12463,12464,12465,12467,12468,13280,13282,13596,13601,14221,14266,14267,14276,
         14327,14354,14430,14488,14748,15408,15689,16173,16174,16175,16176,16177,16178,16245,16358,16506,16524,16939,17034,17039,
         17102,17186,17187,17188,17225,17328,17329,17330,17334,17336,17344,17348,17358,17536,17604,17606,17607,17608,17609,17661,
         17714,17767,17840,17952,18096,18154,18159,18170,18171,18172,18182,18423,18648,18678,18697,18982,19055,19493,20021,20145,
         20427,20619,20854,21223,21287,21319,21409,21767,21784,21801,21815,22038,22076,22275,22374,22466,22482,23653,23654,23655,
         23656,23657,23672,23673,23674,23675,23676,23680,23682,23688,23689,23711,23871,23931,23940,23980,23993,24015,24016,24018,
         24029,24044,24083,24084,24116,24160,24161,24162,24206,24213,24214,24215,24216,24229,24238,24239,24271,24285,24334,24518,
         24546,24547,24633,24635,24644,24664,24673,24681,24744,24785,24789,24790,24871,24872,24899,24920,24922,24960,25026,25060,
         25073,25224,25599,25834,26225,26232,26283,26316,26336,26343,26344,26366,26434,26446,26461,26467,26492,26493,26555,26621,
         26623,26635,26636,26637,26638,26658,26663,26669,26670,26681,26690,26691,26694,26696,26769,26770,26771,26815,26830,26858,
         27002,27206,27249,27254,27259,27260,27270,27283,27284,27286,27287,27288,27330,27332,27333,27370,27401,27410,27483,27533,
         27534,27551,27552,27615,27729,27734,27736,27797,27799,27800,27835,27836,27871,27926,27927,27975,28001,28004,28022,28023,
         28025,28026,28027,28069,28076,28077,28078,28079,28082,28083,28085,28086,28087,28095,28096,28097,28098,28111,28112,28118,
         28123,28124,28129,28132,28138,28158,28186,28188,28199,28201,28213,28221,28233,28246,28249,28255,28257,28258,28268,28288,
         28297,28317,28323,28325,28373,28381,28402,28403,28411,28412,28417,28418,28419,28442,28443,28538,28546,28575,28584,28597,
         28601,28603,28641,28659,28669,28684,28750,28759,28779,28784,28803,28826,28840,28843,28847,28851,28858,28860,28862,28877,
         28882,28902,28916,28917,28918,28923,28931,29013,29044,29076,29120,29124,29128,29133,29306,29329,29330,29331,29333,29334,
         29338,29369,29370,29374,29449,29450,29451,29453,29461,29486,29487,29489,29490,29504,29518,29569,29570,29573,29590,29605,
         29652,29664,29695,29724,29755,29775,29885,29915,30037,30040,30046,30147,30148,30160,30164,30184,30202,30205,30206,30208,
         30222,30250,30260,30276,30277,30278,30283,30284,30286,30287,30291,30325,30333,30340,30387,30409,30422,30448,30482,30541,
         30543,30597,30689,30696,30701,30725,30746,30751,30953,31039,31040,31104,31159,31226,31320,31322,31323,31399,31692,31693,
         31718,31746,31798,31847,32257,32259,32262,32268,32276,32279,32284,32289,32290,32297,32349,32482,32501,32505,32507,32770,
         33288,34206,34545,34747,34750,34797,34829,34969,35113,35558,36103,36129,36130,36156,36494,36681,36853,38359,38360,38845,
         38896,39141,39142,39143,39193,39354,39363,39370,39373,39426,39445,39619,39658,39844,39994,40004,40021,40023,40033,40066,
         40107,40170,40229,40272,40273,40319,40403,40464,40709,40841,40925,41084,41267,41502,41648,42188,42475,42524,42527,42606,
         42607,42711,42766,42780,42789,42877,42938,43181,43218,43339,43367,43368,43374,43456,43480,43542,43598,43992,44220,44221,
         44225,44257,44259,44414,44847,44849,44855,45099,45205,45380,45401,45405,45755,45765,45855,45905,45995,46017,46018,46041,
         46042,46098,46264,46317,46340,46377,46507,46569,46582,46586,46587,46597,46630,46641,46643,46756,46910,46911,46964,47032,
         47071,47081,47130,47131,47132,47134,47135,47136,47150,47151,47190,47202,47231,47232,47309,47310,47544,47591,47642,47720,
         47726,47803,47982,48080,48239,48418,48419,48420,48421,48521,48522,49214,49816,51193,51672,51675,52148,52219,52356,52357,
         52409,52503,52504,52791,52794,52816,53152,54631,74351,74353,74363,74380,74382,74980,74983,75058,75135,75285,75286,76036,
         76037,76038,76039,77232
       )
   AND `LootID` = 0;
-- ---------------------------------------------------------------------------
-- 2-13. No own table; the creature's other difficulty already carries one.
--    13 entries, 19 creature_template_difficulty rows with LootID = 0.
-- ---------------------------------------------------------------------------
UPDATE `creature_template_difficulty`
   SET `LootID` = 8891
 WHERE `Entry` IN (8889, 8890)
   AND `LootID` = 0;

UPDATE `creature_template_difficulty`
   SET `LootID` = 8929
 WHERE `Entry` IN (10076)
   AND `LootID` = 0;

UPDATE `creature_template_difficulty`
   SET `LootID` = 21104
 WHERE `Entry` IN (21148)
   AND `LootID` = 0;

UPDATE `creature_template_difficulty`
   SET `LootID` = 24960
 WHERE `Entry` IN (24966)
   AND `LootID` = 0;

UPDATE `creature_template_difficulty`
   SET `LootID` = 30819
 WHERE `Entry` IN (26692)
   AND `LootID` = 0;

UPDATE `creature_template_difficulty`
   SET `LootID` = 30921
 WHERE `Entry` IN (31321)
   AND `LootID` = 0;

UPDATE `creature_template_difficulty`
   SET `LootID` = 31561
 WHERE `Entry` IN (27656)
   AND `LootID` = 0;

UPDATE `creature_template_difficulty`
   SET `LootID` = 31591
 WHERE `Entry` IN (29117)
   AND `LootID` = 0;

UPDATE `creature_template_difficulty`
   SET `LootID` = 31596
 WHERE `Entry` IN (29118)
   AND `LootID` = 0;

UPDATE `creature_template_difficulty`
   SET `LootID` = 31599
 WHERE `Entry` IN (29216)
   AND `LootID` = 0;

UPDATE `creature_template_difficulty`
   SET `LootID` = 31607
 WHERE `Entry` IN (29217)
   AND `LootID` = 0;

UPDATE `creature_template_difficulty`
   SET `LootID` = 31609
 WHERE `Entry` IN (29335)
   AND `LootID` = 0;
