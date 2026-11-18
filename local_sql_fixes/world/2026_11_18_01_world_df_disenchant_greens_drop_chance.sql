-- Dragonflight disenchant-only greens: retail drop chance instead of 100%
--
-- The Dragon Isles + Khaz Algar entry-content port (2026_10_08_01_world_dragon_isles_khaz_algar_entry_content.sql,
-- tools/tdb-port from the LoreWalker TDB) copied the LoreWalker rows that hold these items at Chance 100,
-- GroupId 0, QuestRequired 0, so every kill of those creatures dropped each of them.  This file sets the
-- 456 such rows on 134 creatures to the retail chance from Wowhead's per-item "Dropped by" data
-- (drops / kills recorded):
--   * the creature's own rate where Wowhead lists the creature for the item (36 rows);
--   * otherwise the item's pooled rate over every creature Wowhead lists (420 rows):
--       200939 Chromatic Pocketwatch: 4510/1808770 = 0.2493%
--       200940 Everflowing Inkwell: 4426/1801911 = 0.2456%
--       200941 Seal of Order: 4248/1724978 = 0.2463%
--       200942 Vibrant Emulsion: 2504/2080419 = 0.1204%
--       200943 Whispering Band: 2565/2382935 = 0.1076%
--       200945 Valiant Hammer: 936/6156318 = 0.0152%
--       200946 Thunderous Blade: 1082/7967668 = 0.01358%
--       200947 Carving of Awakening: 4485/1830962 = 0.245%
--
-- Only rows still at Chance >= 100 change, so the file is idempotent and a row someone tuned since is kept.
-- The other items this port holds at 100% are not touched here (several are retail guaranteed drops).

-- Chromatic Pocketwatch at 0.1335%
UPDATE `creature_loot_template` SET `Chance` = 0.1335
 WHERE `ItemType` = 0 AND `Item` = 200939 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (191476);
-- Chromatic Pocketwatch at 0.1346%
UPDATE `creature_loot_template` SET `Chance` = 0.1346
 WHERE `ItemType` = 0 AND `Item` = 200939 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (185589);
-- Chromatic Pocketwatch at 0.1497%
UPDATE `creature_loot_template` SET `Chance` = 0.1497
 WHERE `ItemType` = 0 AND `Item` = 200939 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (185593);
-- Chromatic Pocketwatch at 0.1511%
UPDATE `creature_loot_template` SET `Chance` = 0.1511
 WHERE `ItemType` = 0 AND `Item` = 200939 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (185594);
-- Chromatic Pocketwatch at 0.2493%
UPDATE `creature_loot_template` SET `Chance` = 0.2493
 WHERE `ItemType` = 0 AND `Item` = 200939 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (181763,184853,184862,185592,185595,186109,186573,186598,186600,186604,186605,186606,186607,186609,186612,186620,186624,186626,186628,186630,186632,186684,187320,187599,187600,187602,187745,187813,187867,187908,187919,187923,187932,187971,188009,188039,188334,188413,188698,188699,189815,190766,190767,190983,191395,191446,191479,191507,191611,191833,192341,192582,193290,193816,193876,194146,194517,195448,195577,196336,196382,196772,197788,197902);
-- Chromatic Pocketwatch at 0.2522%
UPDATE `creature_loot_template` SET `Chance` = 0.2522
 WHERE `ItemType` = 0 AND `Item` = 200939 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (186602);
-- Chromatic Pocketwatch at 0.3177%
UPDATE `creature_loot_template` SET `Chance` = 0.3177
 WHERE `ItemType` = 0 AND `Item` = 200939 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (186219);
-- Everflowing Inkwell at 0.1099%
UPDATE `creature_loot_template` SET `Chance` = 0.1099
 WHERE `ItemType` = 0 AND `Item` = 200940 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (185595);
-- Everflowing Inkwell at 0.1121%
UPDATE `creature_loot_template` SET `Chance` = 0.1121
 WHERE `ItemType` = 0 AND `Item` = 200940 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (191902);
-- Everflowing Inkwell at 0.1123%
UPDATE `creature_loot_template` SET `Chance` = 0.1123
 WHERE `ItemType` = 0 AND `Item` = 200940 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (185593);
-- Everflowing Inkwell at 0.2083%
UPDATE `creature_loot_template` SET `Chance` = 0.2083
 WHERE `ItemType` = 0 AND `Item` = 200940 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (193552);
-- Everflowing Inkwell at 0.2456%
UPDATE `creature_loot_template` SET `Chance` = 0.2456
 WHERE `ItemType` = 0 AND `Item` = 200940 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (180705,181875,184862,185589,185592,185594,186573,186598,186600,186604,186605,186606,186607,186609,186612,186620,186624,186626,186628,186632,186638,186684,186792,187320,187366,187432,187599,187600,187602,187745,187813,187867,187908,187919,187923,187932,187971,188009,188039,188334,188413,188699,188860,189814,189815,190766,190767,190812,190983,191104,191136,191446,191476,191479,191507,191637,191653,191901,192188,192341,192582,193290,193806,193811,194146,194517,194523,194912,195448,195577,195639,196336,196381,196385,196772,197260);
-- Seal of Order at 0.1178%
UPDATE `creature_loot_template` SET `Chance` = 0.1178
 WHERE `ItemType` = 0 AND `Item` = 200941 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (197260);
-- Seal of Order at 0.145%
UPDATE `creature_loot_template` SET `Chance` = 0.145
 WHERE `ItemType` = 0 AND `Item` = 200941 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (186612);
-- Seal of Order at 0.1465%
UPDATE `creature_loot_template` SET `Chance` = 0.1465
 WHERE `ItemType` = 0 AND `Item` = 200941 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (185595);
-- Seal of Order at 0.1794%
UPDATE `creature_loot_template` SET `Chance` = 0.1794
 WHERE `ItemType` = 0 AND `Item` = 200941 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (185589);
-- Seal of Order at 0.2463%
UPDATE `creature_loot_template` SET `Chance` = 0.2463
 WHERE `ItemType` = 0 AND `Item` = 200941 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (180705,181763,184862,185592,185593,185594,186109,186110,186219,186512,186573,186599,186600,186604,186605,186606,186607,186609,186620,186624,186626,186628,186684,186728,186792,187263,187366,187599,187600,187602,187813,187867,187908,187919,187923,187932,187971,188039,188404,188413,188699,189485,189515,189557,189812,189814,189815,190056,190718,190766,190983,191136,191319,191395,191396,191446,191479,191637,191898,191899,192341,192582,193290,193876,194146,194517,195448,195577,196336,196381,196772,198034);
-- Seal of Order at 0.531%
UPDATE `creature_loot_template` SET `Chance` = 0.531
 WHERE `ItemType` = 0 AND `Item` = 200941 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (196767);
-- Vibrant Emulsion at 0.05663%
UPDATE `creature_loot_template` SET `Chance` = 0.05663
 WHERE `ItemType` = 0 AND `Item` = 200942 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (188009);
-- Vibrant Emulsion at 0.09673%
UPDATE `creature_loot_template` SET `Chance` = 0.09673
 WHERE `ItemType` = 0 AND `Item` = 200942 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (186594);
-- Vibrant Emulsion at 0.1123%
UPDATE `creature_loot_template` SET `Chance` = 0.1123
 WHERE `ItemType` = 0 AND `Item` = 200942 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (185593);
-- Vibrant Emulsion at 0.1204%
UPDATE `creature_loot_template` SET `Chance` = 0.1204
 WHERE `ItemType` = 0 AND `Item` = 200942 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (180705,185592,185594,186109,186598,186600,186604,186605,186607,186612,186620,186624,186626,186628,186632,186777,186792,187263,187320,187599,187600,187602,187813,187867,187919,187923,187971,189557,190587,190766,190812,190983,191364,191446,191507,191637,191833,192341,192582,193290,194517,194523,195448,195853,196336,196385,196398,196772);
-- Whispering Band at 0.04221%
UPDATE `creature_loot_template` SET `Chance` = 0.04221
 WHERE `ItemType` = 0 AND `Item` = 200943 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (186604);
-- Whispering Band at 0.04719%
UPDATE `creature_loot_template` SET `Chance` = 0.04719
 WHERE `ItemType` = 0 AND `Item` = 200943 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (188009);
-- Whispering Band at 0.05493%
UPDATE `creature_loot_template` SET `Chance` = 0.05493
 WHERE `ItemType` = 0 AND `Item` = 200943 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (185595);
-- Whispering Band at 0.05804%
UPDATE `creature_loot_template` SET `Chance` = 0.05804
 WHERE `ItemType` = 0 AND `Item` = 200943 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (186594);
-- Whispering Band at 0.1076%
UPDATE `creature_loot_template` SET `Chance` = 0.1076
 WHERE `ItemType` = 0 AND `Item` = 200943 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (184862,185592,185594,186109,186483,186573,186600,186605,186606,186607,186609,186612,186620,186624,186626,186628,186684,186727,186728,186792,187263,187433,187599,187600,187602,187813,187867,187908,187919,187932,187971,188039,188699,189485,189557,190766,190983,191104,191479,191678,192341,192582,193290,193795,193876,194146,195241,195448,196336,196380,197798,198034);
-- Whispering Band at 0.1497%
UPDATE `creature_loot_template` SET `Chance` = 0.1497
 WHERE `ItemType` = 0 AND `Item` = 200943 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (185593);
-- Valiant Hammer at 0.009387%
UPDATE `creature_loot_template` SET `Chance` = 0.009387
 WHERE `ItemType` = 0 AND `Item` = 200945 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (186626);
-- Valiant Hammer at 0.0152%
UPDATE `creature_loot_template` SET `Chance` = 0.0152
 WHERE `ItemType` = 0 AND `Item` = 200945 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (180705,186573,186624,186628,187599,187600,187602,187813,187867,187919,189812,190766,190983,191104,191446,191898,192341,193290,194444,194517,195853,196336,196680);
-- Valiant Hammer at 0.01634%
UPDATE `creature_loot_template` SET `Chance` = 0.01634
 WHERE `ItemType` = 0 AND `Item` = 200945 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (187366);
-- Thunderous Blade at 0.005816%
UPDATE `creature_loot_template` SET `Chance` = 0.005816
 WHERE `ItemType` = 0 AND `Item` = 200946 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (193290);
-- Thunderous Blade at 0.009742%
UPDATE `creature_loot_template` SET `Chance` = 0.009742
 WHERE `ItemType` = 0 AND `Item` = 200946 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (186604);
-- Thunderous Blade at 0.01026%
UPDATE `creature_loot_template` SET `Chance` = 0.01026
 WHERE `ItemType` = 0 AND `Item` = 200946 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (190767);
-- Thunderous Blade at 0.01089%
UPDATE `creature_loot_template` SET `Chance` = 0.01089
 WHERE `ItemType` = 0 AND `Item` = 200946 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (186605);
-- Thunderous Blade at 0.01113%
UPDATE `creature_loot_template` SET `Chance` = 0.01113
 WHERE `ItemType` = 0 AND `Item` = 200946 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (186607);
-- Thunderous Blade at 0.01358%
UPDATE `creature_loot_template` SET `Chance` = 0.01358
 WHERE `ItemType` = 0 AND `Item` = 200946 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (184862,185595,186600,186606,186628,187366,187599,187600,187602,187813,187867,187971,190766,190983,192341,193795,196336);
-- Thunderous Blade at 0.0159%
UPDATE `creature_loot_template` SET `Chance` = 0.0159
 WHERE `ItemType` = 0 AND `Item` = 200946 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (185594);
-- Carving of Awakening at 0.1477%
UPDATE `creature_loot_template` SET `Chance` = 0.1477
 WHERE `ItemType` = 0 AND `Item` = 200947 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (185591);
-- Carving of Awakening at 0.226%
UPDATE `creature_loot_template` SET `Chance` = 0.226
 WHERE `ItemType` = 0 AND `Item` = 200947 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (186598);
-- Carving of Awakening at 0.245%
UPDATE `creature_loot_template` SET `Chance` = 0.245
 WHERE `ItemType` = 0 AND `Item` = 200947 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (184862,185592,185594,185595,186239,186483,186573,186594,186600,186604,186605,186606,186607,186609,186612,186624,186626,186628,186630,186632,186684,186777,186792,187320,187366,187599,187600,187602,187813,187867,187908,187919,187923,187932,187971,188009,188334,188413,188698,189485,189557,189812,189814,189815,190766,190812,190983,191446,191479,191677,191833,191898,191902,192169,192341,192582,193290,193806,193876,194087,194146,194912,195448,195577,196336,196680,196772,197260);
-- Carving of Awakening at 0.25%
UPDATE `creature_loot_template` SET `Chance` = 0.25
 WHERE `ItemType` = 0 AND `Item` = 200947 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (193552);
-- Carving of Awakening at 0.354%
UPDATE `creature_loot_template` SET `Chance` = 0.354
 WHERE `ItemType` = 0 AND `Item` = 200947 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (196767);
-- Carving of Awakening at 0.6989%
UPDATE `creature_loot_template` SET `Chance` = 0.6989
 WHERE `ItemType` = 0 AND `Item` = 200947 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (186219);
