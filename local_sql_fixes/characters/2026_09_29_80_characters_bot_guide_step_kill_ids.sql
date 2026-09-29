-- The kill steps whose `##<entry>` names a creature this world does not spawn
-- (the guide kill-id defect, decision l4 / round 16).
--
-- Evidence. Zygor writes a kill line against the entry the guide was authored
-- on - `kill 1 Ol' Waxbeard##210149` - and the compiler carried that entry
-- verbatim. Seven rows on the four audited instance maps name an entry that has
-- no `creature` row on *any* map while a same-named entry spawns on the row's own
-- map, so `BotDungeonMgr::GuideStepDone` can never see the target die and the step
-- is retired by the 25 s arrive-hold instead of by the boss dying:
--
--   2651 210149 Ol' Waxbeard        -> 210153  (59 yd from the step's own point)
--   2651 222096 The Candle King     -> 208745  (7.6 yd)
--   2652 221586 Speaker Dorlita     -> 213216
--   2652 219440 Void Speaker Eirich -> 213119  (the guide's name; 219440's template
--                                               is "High Speaker Eirich")
--   2661 210267 I'pa                -> 222951
--   2661 218000 Benk Buzzbee        -> 218002
--   2830 247283 Soul-Scribe         -> 239058
--
-- The same rule - a phantom entry, a same-named entry spawned on the row's own
-- instance map, the spawn nearest the step's own point when several share the
-- name - finds 73 more rows across 26 further instance maps. They are the same
-- defect and one boot applies both, so they are here too.
--
-- The source fix is the compiler: `resolve_dungeon_kill_ids()` in
-- `tools/guide-compiler/compile_guides.py` repoints these rows as it compiles
-- (and flags the ones it cannot - `npc_id_unspawned`, named in `coverage.txt`),
-- so the next `import-routes.sh --compile` imports the ids above by itself and
-- every statement here becomes a no-op. This file is the live table's stopgap in
-- the meantime; it is *not* applied by the tooling (the boot updater runs it once,
-- its name being newer than 2026_09_29_02), and each statement is guarded on the
-- row's own identity, so applying it twice affects 0 rows.
--
-- Deliberately not changed:
--   * 2515's four kill rows (186644 Leymor, 186739 Azureblade, 199614 Telash
--     Greywing, 186738 Umbrelskul): every id is spawned on the map, so the
--     phantom rule above does not apply to any of them. (Superseded for 199614:
--     it is a *decoy* spawned on the map - no `ScriptName`, `unit_flags` 832 -
--     and 2026_09_29_81_characters_bot_guide_step_decoy_kill_ids.sql moves the
--     row to the scripted 186737.)
--   * 2662's three kill rows: a map-wide spawn gap, not an id mismatch. 211087
--     Speaker Shadowcrown and 211089 Anub'ikkaj are phantoms with no same-named
--     spawn on 2662 either, and 224552 Rasha'nan spawns on 2660 (the instance's
--     other map). The compiler keeps all three and flags the first two.
--   * the 143 rows whose entry spawns on *another* map: a shared or scripted
--     spawn is a real creature, so those belong to the guide-keying question
--     (roadmap item 219), not this one.
--   * 1862 Gorak Tul and 1864 Lord Stormsong: two same-named spawns and no
--     `world_x`/`world_y` on the row to choose between them - kept rather than
--     guessed (the compiler flags them the same way).

-- Generated from the live table; each guard is the row's own identity.

-- instance map 1
-- Deathwing | step 14: 46471 -> 39867
UPDATE `bot_guide_step` SET `npc_id` = 39867
 WHERE `id` = 163563 AND `action` = 'kill' AND `npc_id` = 46471
   AND `instance_map` = 1 AND `step_order` = 14
   AND `guide` = 'Dungeon Guides\\Cataclysm Raids\\Dragon Soul' AND `npc_name` = 'Deathwing';
-- Deathwing | step 15: 46471 -> 39867
UPDATE `bot_guide_step` SET `npc_id` = 39867
 WHERE `id` = 163578 AND `action` = 'kill' AND `npc_id` = 46471
   AND `instance_map` = 1 AND `step_order` = 15
   AND `guide` = 'Dungeon Guides\\Cataclysm Raids\\Dragon Soul' AND `npc_name` = 'Deathwing';

-- instance map 47
-- Roogug | step 3: 74948 -> 6168
UPDATE `bot_guide_step` SET `npc_id` = 6168
 WHERE `id` = 157762 AND `action` = 'kill' AND `npc_id` = 74948
   AND `instance_map` = 47 AND `step_order` = 3
   AND `guide` = 'Dungeon Guides\\Classic Dungeons\\Razorfen Kraul' AND `npc_name` = 'Roogug';

-- instance map 129
-- Mordresh Fire Eye | step 5: 74347 -> 7357
UPDATE `bot_guide_step` SET `npc_id` = 7357
 WHERE `id` = 157725 AND `action` = 'kill' AND `npc_id` = 74347
   AND `instance_map` = 129 AND `step_order` = 5
   AND `guide` = 'Dungeon Guides\\Classic Dungeons\\Razorfen Downs' AND `npc_name` = 'Mordresh Fire Eye';

-- instance map 571
-- Gormok the Impaler | step 3: 34796 -> 35469
UPDATE `bot_guide_step` SET `npc_id` = 35469
 WHERE `id` = 161824 AND `action` = 'kill' AND `npc_id` = 34796
   AND `instance_map` = 571 AND `step_order` = 3
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Crusader' AND `npc_name` = 'Gormok the Impaler';
-- Gormok the Impaler | step 4: 34796 -> 35469
UPDATE `bot_guide_step` SET `npc_id` = 35469
 WHERE `id` = 161970 AND `action` = 'kill' AND `npc_id` = 34796
   AND `instance_map` = 571 AND `step_order` = 4
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Grand Crusader' AND `npc_name` = 'Gormok the Impaler';
-- Icehowl | step 5: 34797 -> 35470
UPDATE `bot_guide_step` SET `npc_id` = 35470
 WHERE `id` = 161844 AND `action` = 'kill' AND `npc_id` = 34797
   AND `instance_map` = 571 AND `step_order` = 5
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Crusader' AND `npc_name` = 'Icehowl';
-- Iceshatter | step 5: 122522 -> 27007
UPDATE `bot_guide_step` SET `npc_id` = 27007
 WHERE `id` = 171318 AND `action` = 'kill' AND `npc_id` = 122522
   AND `instance_map` = 571 AND `step_order` = 5
   AND `guide` = 'Dungeon Guides\\Legion Scenarios\\The Deaths of Chromie Speed Run' AND `npc_name` = 'Iceshatter';
-- Gormok the Impaler | step 6: 34796 -> 35469
UPDATE `bot_guide_step` SET `npc_id` = 35469
 WHERE `id` = 161850 AND `action` = 'kill' AND `npc_id` = 34796
   AND `instance_map` = 571 AND `step_order` = 6
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Crusader' AND `npc_name` = 'Gormok the Impaler';
-- Icehowl | step 6: 34797 -> 35470
UPDATE `bot_guide_step` SET `npc_id` = 35470
 WHERE `id` = 161992 AND `action` = 'kill' AND `npc_id` = 34797
   AND `instance_map` = 571 AND `step_order` = 6
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Grand Crusader' AND `npc_name` = 'Icehowl';
-- Gormok the Impaler | step 7: 34796 -> 35469
UPDATE `bot_guide_step` SET `npc_id` = 35469
 WHERE `id` = 161999 AND `action` = 'kill' AND `npc_id` = 34796
   AND `instance_map` = 571 AND `step_order` = 7
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Grand Crusader' AND `npc_name` = 'Gormok the Impaler';
-- Bloodfeast | step 8: 122524 -> 27008
UPDATE `bot_guide_step` SET `npc_id` = 27008
 WHERE `id` = 171331 AND `action` = 'kill' AND `npc_id` = 122524
   AND `instance_map` = 571 AND `step_order` = 8
   AND `guide` = 'Dungeon Guides\\Legion Scenarios\\The Deaths of Chromie Speed Run' AND `npc_name` = 'Bloodfeast';
-- Icehowl | step 8: 34797 -> 35470
UPDATE `bot_guide_step` SET `npc_id` = 35470
 WHERE `id` = 161871 AND `action` = 'kill' AND `npc_id` = 34797
   AND `instance_map` = 571 AND `step_order` = 8
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Crusader' AND `npc_name` = 'Icehowl';
-- Bonesunder | step 9: 122521 -> 27006
UPDATE `bot_guide_step` SET `npc_id` = 27006
 WHERE `id` = 171334 AND `action` = 'kill' AND `npc_id` = 122521
   AND `instance_map` = 571 AND `step_order` = 9
   AND `guide` = 'Dungeon Guides\\Legion Scenarios\\The Deaths of Chromie Speed Run' AND `npc_name` = 'Bonesunder';
-- Icehowl | step 9: 34797 -> 35470
UPDATE `bot_guide_step` SET `npc_id` = 35470
 WHERE `id` = 162021 AND `action` = 'kill' AND `npc_id` = 34797
   AND `instance_map` = 571 AND `step_order` = 9
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Grand Crusader' AND `npc_name` = 'Icehowl';
-- Dregmar Runebrand | step 10: 122519 -> 27003
UPDATE `bot_guide_step` SET `npc_id` = 27003
 WHERE `id` = 171337 AND `action` = 'kill' AND `npc_id` = 122519
   AND `instance_map` = 571 AND `step_order` = 10
   AND `guide` = 'Dungeon Guides\\Legion Scenarios\\The Deaths of Chromie Speed Run' AND `npc_name` = 'Dregmar Runebrand';
-- Icefist | step 12: 122520 -> 27004
UPDATE `bot_guide_step` SET `npc_id` = 27004
 WHERE `id` = 171344 AND `action` = 'kill' AND `npc_id` = 122520
   AND `instance_map` = 571 AND `step_order` = 12
   AND `guide` = 'Dungeon Guides\\Legion Scenarios\\The Deaths of Chromie Speed Run' AND `npc_name` = 'Icefist';
-- Eydis Darkbane | step 18: 34496 -> 36066
UPDATE `bot_guide_step` SET `npc_id` = 36066
 WHERE `id` = 161921 AND `action` = 'kill' AND `npc_id` = 34496
   AND `instance_map` = 571 AND `step_order` = 18
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Crusader' AND `npc_name` = 'Eydis Darkbane';
-- Fjola Lightbane | step 18: 34497 -> 36065
UPDATE `bot_guide_step` SET `npc_id` = 36065
 WHERE `id` = 161915 AND `action` = 'kill' AND `npc_id` = 34497
   AND `instance_map` = 571 AND `step_order` = 18
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Crusader' AND `npc_name` = 'Fjola Lightbane';
-- Eydis Darkbane | step 19: 34496 -> 36066
UPDATE `bot_guide_step` SET `npc_id` = 36066
 WHERE `id` = 161936 AND `action` = 'kill' AND `npc_id` = 34496
   AND `instance_map` = 571 AND `step_order` = 19
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Crusader' AND `npc_name` = 'Eydis Darkbane';
-- Eydis Darkbane | step 19: 34496 -> 36066
UPDATE `bot_guide_step` SET `npc_id` = 36066
 WHERE `id` = 162074 AND `action` = 'kill' AND `npc_id` = 34496
   AND `instance_map` = 571 AND `step_order` = 19
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Grand Crusader' AND `npc_name` = 'Eydis Darkbane';
-- Fjola Lightbane | step 19: 34497 -> 36065
UPDATE `bot_guide_step` SET `npc_id` = 36065
 WHERE `id` = 161930 AND `action` = 'kill' AND `npc_id` = 34497
   AND `instance_map` = 571 AND `step_order` = 19
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Crusader' AND `npc_name` = 'Fjola Lightbane';
-- Fjola Lightbane | step 19: 34497 -> 36065
UPDATE `bot_guide_step` SET `npc_id` = 36065
 WHERE `id` = 162069 AND `action` = 'kill' AND `npc_id` = 34497
   AND `instance_map` = 571 AND `step_order` = 19
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Grand Crusader' AND `npc_name` = 'Fjola Lightbane';
-- Eydis Darkbane | step 20: 34496 -> 36066
UPDATE `bot_guide_step` SET `npc_id` = 36066
 WHERE `id` = 162090 AND `action` = 'kill' AND `npc_id` = 34496
   AND `instance_map` = 571 AND `step_order` = 20
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Grand Crusader' AND `npc_name` = 'Eydis Darkbane';
-- Fjola Lightbane | step 20: 34497 -> 36065
UPDATE `bot_guide_step` SET `npc_id` = 36065
 WHERE `id` = 162085 AND `action` = 'kill' AND `npc_id` = 34497
   AND `instance_map` = 571 AND `step_order` = 20
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Trial of the Grand Crusader' AND `npc_name` = 'Fjola Lightbane';
-- Prince Valanar | step 27: 37970 -> 25601
UPDATE `bot_guide_step` SET `npc_id` = 25601
 WHERE `id` = 161329 AND `action` = 'kill' AND `npc_id` = 37970
   AND `instance_map` = 571 AND `step_order` = 27
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Icecrown Citadel' AND `npc_name` = 'Prince Valanar';
-- Prince Valanar | step 28: 37970 -> 25601
UPDATE `bot_guide_step` SET `npc_id` = 25601
 WHERE `id` = 161342 AND `action` = 'kill' AND `npc_id` = 37970
   AND `instance_map` = 571 AND `step_order` = 28
   AND `guide` = 'Dungeon Guides\\Northrend Raids\\Icecrown Citadel' AND `npc_name` = 'Prince Valanar';

-- instance map 658
-- Scourgelord Tyrannus | step 10: 36658 -> 36794
UPDATE `bot_guide_step` SET `npc_id` = 36794
 WHERE `id` = 160967 AND `action` = 'kill' AND `npc_id` = 36658
   AND `instance_map` = 658 AND `step_order` = 10
   AND `guide` = 'Dungeon Guides\\Northrend Dungeons\\Pit of Saron' AND `npc_name` = 'Scourgelord Tyrannus';

-- instance map 870
-- General Nazgrim | step 20: 71515 -> 66190, 4153.0 yd from the step's point
UPDATE `bot_guide_step` SET `npc_id` = 66190
 WHERE `id` = 164359 AND `action` = 'kill' AND `npc_id` = 71515
   AND `instance_map` = 870 AND `step_order` = 20
   AND `guide` = 'Dungeon Guides\\Pandaria Raids\\Siege of Orgrimmar' AND `npc_name` = 'General Nazgrim';

-- instance map 1182
-- Vigilant Kaathar | step 2: 86217 -> 75839
UPDATE `bot_guide_step` SET `npc_id` = 75839
 WHERE `id` = 164664 AND `action` = 'kill' AND `npc_id` = 86217
   AND `instance_map` = 1182 AND `step_order` = 2
   AND `guide` = 'Dungeon Guides\\Draenor Dungeons\\Auchindoun' AND `npc_name` = 'Vigilant Kaathar';
-- Soulbinder Nyami | step 5: 86218 -> 77810
UPDATE `bot_guide_step` SET `npc_id` = 77810
 WHERE `id` = 164678 AND `action` = 'kill' AND `npc_id` = 86218
   AND `instance_map` = 1182 AND `step_order` = 5
   AND `guide` = 'Dungeon Guides\\Draenor Dungeons\\Auchindoun' AND `npc_name` = 'Soulbinder Nyami';

-- instance map 1195
-- Oshir | step 9: 86232 -> 79852
UPDATE `bot_guide_step` SET `npc_id` = 79852
 WHERE `id` = 164963 AND `action` = 'kill' AND `npc_id` = 86232
   AND `instance_map` = 1195 AND `step_order` = 9
   AND `guide` = 'Dungeon Guides\\Draenor Dungeons\\Iron Docks' AND `npc_name` = 'Oshir';
-- Skulloc | step 11: 86233 -> 83612
UPDATE `bot_guide_step` SET `npc_id` = 83612
 WHERE `id` = 164975 AND `action` = 'kill' AND `npc_id` = 86233
   AND `instance_map` = 1195 AND `step_order` = 11
   AND `guide` = 'Dungeon Guides\\Draenor Dungeons\\Iron Docks' AND `npc_name` = 'Skulloc';

-- instance map 1466
-- Shade of Xavius | step 8: 101403 -> 99192
UPDATE `bot_guide_step` SET `npc_id` = 99192
 WHERE `id` = 153381 AND `action` = 'kill' AND `npc_id` = 101403
   AND `instance_map` = 1466 AND `step_order` = 8
   AND `guide` = 'Dungeon Guides\\Legion Dungeons\\Darkheart Thicket' AND `npc_name` = 'Shade of Xavius';

-- instance map 1477
-- Hyrja | step 6: 96646 -> 95833
UPDATE `bot_guide_step` SET `npc_id` = 95833
 WHERE `id` = 153444 AND `action` = 'kill' AND `npc_id` = 96646
   AND `instance_map` = 1477 AND `step_order` = 6
   AND `guide` = 'Dungeon Guides\\Legion Dungeons\\Halls of Valor' AND `npc_name` = 'Hyrja';
-- Fenryr | step 9: 99868 -> 95674
UPDATE `bot_guide_step` SET `npc_id` = 95674
 WHERE `id` = 153451 AND `action` = 'kill' AND `npc_id` = 99868
   AND `instance_map` = 1477 AND `step_order` = 9
   AND `guide` = 'Dungeon Guides\\Legion Dungeons\\Halls of Valor' AND `npc_name` = 'Fenryr';

-- instance map 1493
-- Glazer | step 7: 99865 -> 95887
UPDATE `bot_guide_step` SET `npc_id` = 95887
 WHERE `id` = 153631 AND `action` = 'kill' AND `npc_id` = 99865
   AND `instance_map` = 1493 AND `step_order` = 7
   AND `guide` = 'Dungeon Guides\\Legion Dungeons\\Vault of the Wardens' AND `npc_name` = 'Glazer';

-- instance map 1501
-- Kur'talos Ravencrest | step 12: 113046 -> 98965
UPDATE `bot_guide_step` SET `npc_id` = 98965
 WHERE `id` = 153233 AND `action` = 'kill' AND `npc_id` = 113046
   AND `instance_map` = 1501 AND `step_order` = 12
   AND `guide` = 'Dungeon Guides\\Legion Dungeons\\Black Rook Hold' AND `npc_name` = 'Kur''talos Ravencrest';

-- instance map 1530
-- Gul'dan | step 1: 105503 -> 104154
UPDATE `bot_guide_step` SET `npc_id` = 104154
 WHERE `id` = 154635 AND `action` = 'kill' AND `npc_id` = 105503
   AND `instance_map` = 1530 AND `step_order` = 1
   AND `guide` = 'Dungeon Guides\\Legion Raids\\Nighthold - Betrayer''s Rise (LFR)' AND `npc_name` = 'Gul''dan';
-- Gul'dan | step 2: 105503 -> 104154
UPDATE `bot_guide_step` SET `npc_id` = 104154
 WHERE `id` = 154654 AND `action` = 'kill' AND `npc_id` = 105503
   AND `instance_map` = 1530 AND `step_order` = 2
   AND `guide` = 'Dungeon Guides\\Legion Raids\\Nighthold - Betrayer''s Rise (LFR)' AND `npc_name` = 'Gul''dan';
-- Gul'dan | step 3: 105503 -> 104154
UPDATE `bot_guide_step` SET `npc_id` = 104154
 WHERE `id` = 154676 AND `action` = 'kill' AND `npc_id` = 105503
   AND `instance_map` = 1530 AND `step_order` = 3
   AND `guide` = 'Dungeon Guides\\Legion Raids\\Nighthold - Betrayer''s Rise (LFR)' AND `npc_name` = 'Gul''dan';
-- Krosus | step 4: 101002 -> 103999, 6.1 yd from the step's point
UPDATE `bot_guide_step` SET `npc_id` = 103999
 WHERE `id` = 154715 AND `action` = 'kill' AND `npc_id` = 101002
   AND `instance_map` = 1530 AND `step_order` = 4
   AND `guide` = 'Dungeon Guides\\Legion Raids\\Nighthold - Nightspire (LFR)' AND `npc_name` = 'Krosus';

-- instance map 1648
-- Guarm | step 7: 114344 -> 114323
UPDATE `bot_guide_step` SET `npc_id` = 114323
 WHERE `id` = 155395 AND `action` = 'kill' AND `npc_id` = 114344
   AND `instance_map` = 1648 AND `step_order` = 7
   AND `guide` = 'Dungeon Guides\\Legion Raids\\Trial of Valor - (LFR)' AND `npc_name` = 'Guarm';
-- Guarm | step 7: 114344 -> 114323
UPDATE `bot_guide_step` SET `npc_id` = 114323
 WHERE `id` = 155477 AND `action` = 'kill' AND `npc_id` = 114344
   AND `instance_map` = 1648 AND `step_order` = 7
   AND `guide` = 'Dungeon Guides\\Legion Raids\\Trial of Valor - Normal/Heroic' AND `npc_name` = 'Guarm';
-- Guarm | step 7: 114344 -> 114323
UPDATE `bot_guide_step` SET `npc_id` = 114323
 WHERE `id` = 155564 AND `action` = 'kill' AND `npc_id` = 114344
   AND `instance_map` = 1648 AND `step_order` = 7
   AND `guide` = 'Dungeon Guides\\Legion Raids\\Trial of Valor - Mythic' AND `npc_name` = 'Guarm';

-- instance map 1677
-- Dreadwing | step 9: 120405 -> 120556, 28.3 yd from the step's point
UPDATE `bot_guide_step` SET `npc_id` = 120556
 WHERE `id` = 153280 AND `action` = 'kill' AND `npc_id` = 120405
   AND `instance_map` = 1677 AND `step_order` = 9
   AND `guide` = 'Dungeon Guides\\Legion Dungeons\\Cathedral of Eternal Night' AND `npc_name` = 'Dreadwing';

-- instance map 1712
-- Garothi Worldbreaker | step 2: 123371 -> 122450
UPDATE `bot_guide_step` SET `npc_id` = 122450
 WHERE `id` = 156463 AND `action` = 'kill' AND `npc_id` = 123371
   AND `instance_map` = 1712 AND `step_order` = 2
   AND `guide` = 'Dungeon Guides\\Legion Raids\\Antorus, the Burning Throne' AND `npc_name` = 'Garothi Worldbreaker';
-- Garothi Worldbreaker | step 2: 123371 -> 122450
UPDATE `bot_guide_step` SET `npc_id` = 122450
 WHERE `id` = 156667 AND `action` = 'kill' AND `npc_id` = 123371
   AND `instance_map` = 1712 AND `step_order` = 2
   AND `guide` = 'Dungeon Guides\\Legion Raids\\Antorus, the Burning Throne - Light''s Breach (LFR)' AND `npc_name` = 'Garothi Worldbreaker';

-- instance map 1753
-- Zuraal the Ascended | step 2: 1 -> 122313
UPDATE `bot_guide_step` SET `npc_id` = 122313
 WHERE `id` = 153554 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1753 AND `step_order` = 2
   AND `guide` = 'Dungeon Guides\\Legion Dungeons\\Seat of the Triumvirate' AND `npc_name` = 'Zuraal the Ascended';
-- Viceroy Nezhar | step 8: 124309 -> 122056
UPDATE `bot_guide_step` SET `npc_id` = 122056
 WHERE `id` = 153578 AND `action` = 'kill' AND `npc_id` = 124309
   AND `instance_map` = 1753 AND `step_order` = 8
   AND `guide` = 'Dungeon Guides\\Legion Dungeons\\Seat of the Triumvirate' AND `npc_name` = 'Viceroy Nezhar';
-- Viceroy Nezhar | step 8: 1 -> 122056
UPDATE `bot_guide_step` SET `npc_id` = 122056
 WHERE `id` = 153590 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1753 AND `step_order` = 8
   AND `guide` = 'Dungeon Guides\\Legion Dungeons\\Seat of the Triumvirate' AND `npc_name` = 'Viceroy Nezhar';
-- L'ura | step 10: 122314 -> 124729
UPDATE `bot_guide_step` SET `npc_id` = 124729
 WHERE `id` = 153593 AND `action` = 'kill' AND `npc_id` = 122314
   AND `instance_map` = 1753 AND `step_order` = 10
   AND `guide` = 'Dungeon Guides\\Legion Dungeons\\Seat of the Triumvirate' AND `npc_name` = 'L''ura';
-- L'ura | step 10: 1 -> 124729
UPDATE `bot_guide_step` SET `npc_id` = 124729
 WHERE `id` = 153609 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1753 AND `step_order` = 10
   AND `guide` = 'Dungeon Guides\\Legion Dungeons\\Seat of the Triumvirate' AND `npc_name` = 'L''ura';

-- instance map 1762
-- The Golden Serpent | step 1: 1 -> 135322
UPDATE `bot_guide_step` SET `npc_id` = 135322
 WHERE `id` = 152434 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1762 AND `step_order` = 1
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Kings'' Rest' AND `npc_name` = 'The Golden Serpent';
-- Mchimba the Embalmer | step 2: 1 -> 134993
UPDATE `bot_guide_step` SET `npc_id` = 134993
 WHERE `id` = 152442 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1762 AND `step_order` = 2
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Kings'' Rest' AND `npc_name` = 'Mchimba the Embalmer';

-- instance map 1763
-- Priestess Alun'za | step 1: 129614 -> 122967
UPDATE `bot_guide_step` SET `npc_id` = 122967
 WHERE `id` = 152368 AND `action` = 'kill' AND `npc_id` = 129614
   AND `instance_map` = 1763 AND `step_order` = 1
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Atal''Dazar' AND `npc_name` = 'Priestess Alun''za';
-- Priestess Alun'za | step 1: 1 -> 122967
UPDATE `bot_guide_step` SET `npc_id` = 122967
 WHERE `id` = 152375 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1763 AND `step_order` = 1
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Atal''Dazar' AND `npc_name` = 'Priestess Alun''za';
-- Vol'kaal | step 2: 129399 -> 122965
UPDATE `bot_guide_step` SET `npc_id` = 122965
 WHERE `id` = 152376 AND `action` = 'kill' AND `npc_id` = 129399
   AND `instance_map` = 1763 AND `step_order` = 2
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Atal''Dazar' AND `npc_name` = 'Vol''kaal';
-- Vol'kaal | step 2: 1 -> 122965
UPDATE `bot_guide_step` SET `npc_id` = 122965
 WHERE `id` = 152383 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1763 AND `step_order` = 2
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Atal''Dazar' AND `npc_name` = 'Vol''kaal';
-- Rezan | step 3: 139590 -> 122963
UPDATE `bot_guide_step` SET `npc_id` = 122963
 WHERE `id` = 152384 AND `action` = 'kill' AND `npc_id` = 139590
   AND `instance_map` = 1763 AND `step_order` = 3
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Atal''Dazar' AND `npc_name` = 'Rezan';
-- Rezan | step 3: 1 -> 122963
UPDATE `bot_guide_step` SET `npc_id` = 122963
 WHERE `id` = 152392 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1763 AND `step_order` = 3
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Atal''Dazar' AND `npc_name` = 'Rezan';
-- Yazma | step 4: 129412 -> 122968
UPDATE `bot_guide_step` SET `npc_id` = 122968
 WHERE `id` = 152393 AND `action` = 'kill' AND `npc_id` = 129412
   AND `instance_map` = 1763 AND `step_order` = 4
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Atal''Dazar' AND `npc_name` = 'Yazma';
-- Yazma | step 4: 1 -> 122968
UPDATE `bot_guide_step` SET `npc_id` = 122968
 WHERE `id` = 152399 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1763 AND `step_order` = 4
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Atal''Dazar' AND `npc_name` = 'Yazma';

-- instance map 1841
-- Elder Leaxa | step 1: 1 -> 131318
UPDATE `bot_guide_step` SET `npc_id` = 131318
 WHERE `id` = 152678 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1841 AND `step_order` = 1
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\The Underrot' AND `npc_name` = 'Elder Leaxa';
-- Cragmaw the Infested | step 2: 1 -> 131817
UPDATE `bot_guide_step` SET `npc_id` = 131817
 WHERE `id` = 152686 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1841 AND `step_order` = 2
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\The Underrot' AND `npc_name` = 'Cragmaw the Infested';
-- Sporecaller Zancha | step 3: 1 -> 131383
UPDATE `bot_guide_step` SET `npc_id` = 131383
 WHERE `id` = 152693 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1841 AND `step_order` = 3
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\The Underrot' AND `npc_name` = 'Sporecaller Zancha';

-- instance map 1862
-- Raal the Gluttonous | step 3: 1 -> 131863
UPDATE `bot_guide_step` SET `npc_id` = 131863
 WHERE `id` = 152726 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1862 AND `step_order` = 3
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Waycrest Manor' AND `npc_name` = 'Raal the Gluttonous';

-- instance map 1864
-- Aqu'sirr | step 1: 1 -> 134056
UPDATE `bot_guide_step` SET `npc_id` = 134056
 WHERE `id` = 170148 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1864 AND `step_order` = 1
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Shrine of the Storm' AND `npc_name` = 'Aqu''sirr';
-- Vol'zith the Whisperer | step 4: 1 -> 134069
UPDATE `bot_guide_step` SET `npc_id` = 134069
 WHERE `id` = 170151 AND `action` = 'kill' AND `npc_id` = 1
   AND `instance_map` = 1864 AND `step_order` = 4
   AND `guide` = 'Dungeon Guides\\Battle for Azeroth Dungeons\\Shrine of the Storm' AND `npc_name` = 'Vol''zith the Whisperer';

-- instance map 2569
-- Scalecommander Sarkareth | step 7: 205319 -> 202416
UPDATE `bot_guide_step` SET `npc_id` = 202416
 WHERE `id` = 167682 AND `action` = 'kill' AND `npc_id` = 205319
   AND `instance_map` = 2569 AND `step_order` = 7
   AND `guide` = 'Dungeon Guides\\Dragonflight Raids\\Aberrus, The Shadowed Crucible' AND `npc_name` = 'Scalecommander Sarkareth';

-- instance map 2651
-- Ol' Waxbeard | step 0: 210149 -> 210153
UPDATE `bot_guide_step` SET `npc_id` = 210153
 WHERE `id` = 169622 AND `action` = 'kill' AND `npc_id` = 210149
   AND `instance_map` = 2651 AND `step_order` = 0
   AND `guide` = 'Dungeon Guides\\The War Within Dungeons\\Darkflame Cleft' AND `npc_name` = 'Ol'' Waxbeard';
-- The Candle King | step 2: 222096 -> 208745
UPDATE `bot_guide_step` SET `npc_id` = 208745
 WHERE `id` = 169631 AND `action` = 'kill' AND `npc_id` = 222096
   AND `instance_map` = 2651 AND `step_order` = 2
   AND `guide` = 'Dungeon Guides\\The War Within Dungeons\\Darkflame Cleft' AND `npc_name` = 'The Candle King';

-- instance map 2652
-- Speaker Dorlita | step 3: 221586 -> 213216
UPDATE `bot_guide_step` SET `npc_id` = 213216
 WHERE `id` = 169690 AND `action` = 'kill' AND `npc_id` = 221586
   AND `instance_map` = 2652 AND `step_order` = 3
   AND `guide` = 'Dungeon Guides\\The War Within Dungeons\\The Stonevault' AND `npc_name` = 'Speaker Dorlita';
-- Void Speaker Eirich | step 4: 219440 -> 213119
UPDATE `bot_guide_step` SET `npc_id` = 213119
 WHERE `id` = 169700 AND `action` = 'kill' AND `npc_id` = 219440
   AND `instance_map` = 2652 AND `step_order` = 4
   AND `guide` = 'Dungeon Guides\\The War Within Dungeons\\The Stonevault' AND `npc_name` = 'Void Speaker Eirich';

-- instance map 2661
-- I'pa | step 1: 210267 -> 222951
UPDATE `bot_guide_step` SET `npc_id` = 222951
 WHERE `id` = 169607 AND `action` = 'kill' AND `npc_id` = 210267
   AND `instance_map` = 2661 AND `step_order` = 1
   AND `guide` = 'Dungeon Guides\\The War Within Dungeons\\Cinderbrew Meadery' AND `npc_name` = 'I''pa';
-- Benk Buzzbee | step 2: 218000 -> 218002
UPDATE `bot_guide_step` SET `npc_id` = 218002
 WHERE `id` = 169612 AND `action` = 'kill' AND `npc_id` = 218000
   AND `instance_map` = 2661 AND `step_order` = 2
   AND `guide` = 'Dungeon Guides\\The War Within Dungeons\\Cinderbrew Meadery' AND `npc_name` = 'Benk Buzzbee';

-- instance map 2773
-- Geezle Gigazap | step 3: 236950 -> 226404
UPDATE `bot_guide_step` SET `npc_id` = 226404
 WHERE `id` = 169730 AND `action` = 'kill' AND `npc_id` = 236950
   AND `instance_map` = 2773 AND `step_order` = 3
   AND `guide` = 'Dungeon Guides\\The War Within Dungeons\\Operation: Floodgate' AND `npc_name` = 'Geezle Gigazap';

-- instance map 2813
-- Kystia Manaheart | step 1: 252458 -> 234648
UPDATE `bot_guide_step` SET `npc_id` = 234648
 WHERE `id` = 168188 AND `action` = 'kill' AND `npc_id` = 252458
   AND `instance_map` = 2813 AND `step_order` = 1
   AND `guide` = 'Dungeon Guides\\Midnight Dungeons\\Murder Row' AND `npc_name` = 'Kystia Manaheart';

-- instance map 2825
-- The Hoardmonger | step 1: 248710 -> 241812
UPDATE `bot_guide_step` SET `npc_id` = 241812
 WHERE `id` = 168160 AND `action` = 'kill' AND `npc_id` = 248710
   AND `instance_map` = 2825 AND `step_order` = 1
   AND `guide` = 'Dungeon Guides\\Midnight Dungeons\\Den of Nalorakk' AND `npc_name` = 'The Hoardmonger';

-- instance map 2830
-- Soul-Scribe | step 2: 247283 -> 239058
UPDATE `bot_guide_step` SET `npc_id` = 239058
 WHERE `id` = 169961 AND `action` = 'kill' AND `npc_id` = 247283
   AND `instance_map` = 2830 AND `step_order` = 2
   AND `guide` = 'Dungeon Guides\\The War Within Dungeons\\Eco-Dome Al''dani' AND `npc_name` = 'Soul-Scribe';
