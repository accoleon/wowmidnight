-- WHAT IS WRONG (measured on the live DB)
-- `world.creature_template_gossip` binds five entries to five menus, each
-- with exactly one `gossip_menu_option` row (`OrderIndex` 0, text
-- 'Proceed onward.', `GossipNpcOptionID`/`SpellID`/`ActionMenuID`/
-- `ActionPoiID` all empty, `BoxMoney` 0 - an option with no action of any
-- kind), and only 194602 has `AIName = 'SmartAI'`:
-- entry menu spawns on 2515 z of its spawns state
-- 194602 28961 1 511.08 SmartAI
-- 194712 29009 3 509.26/509.38/509.42 AIName ''
-- 194713 29011 1 425.67 AIName ''
-- 194714 29012 1 344.55 AIName ''
-- 194715 29013 3 340.51/340.52/340.53 AIName ''
-- 194618 (none) 1 508.08 cosmetic
-- 195432 (none) 1 426.69 cosmetic
-- 195434 (none) 1 426.34 cosmetic
-- 199545 (none) 1 339.63 cosmetic
-- With `AIName` empty no `smart_scripts` row of the entry can run
-- (`SmartScriptMgr.cpp:113` skips rows whose creature is not `SmartAI`),
-- so the option has nothing to do - the reported "clicking does nothing".
-- entry menu npc_text broadcast_text sentence
-- 194712 29009 590027 228160 "The runes in this book suggest it can take you to the middle ring
-- within the Crystal Chambers."
-- 194713 29011 590028 228350 "The runes in this book suggest it can take you to the Mausoleum of
-- Legends Entrance."
-- 194714 29012 590029 228351 "The runes in this book suggest it can take you to the bottom ring
-- 194715 29013 590030 228354 "The runes in this book suggest it can take you to Sindragosa's Lament."
-- THE RINGS AND THE OTHER TWO NAMES, MEASURED (map 2515)
-- Clustering the client's own navmesh (`data/mmaps/2515_*.mmtile`, area 11
-- = NAV_AREA_GROUND, 5894 polygons) into walkable surfaces by height gives
-- four floors inside the Crystal Chambers shaft (x -5404..-5170, y 960..1240):
-- z 507.8..519.7 top ring
-- z 424.8..434.3 middle ring
-- z 339.3..348.8 bottom ring
-- z 158.0..176.6 shaft floor (Umbrelskul's arena)
-- The two names that are not rings are in the client's own data as map
-- labels - `data/dbc/enUS/AreaPOI.db2`, the pins the dungeon map draws
-- (read positionally: the file's layout hash 0xA8930CBB matches the core's
-- own `AreaPOIMeta`, DB2Metadata.h:808, which the core never loads):
-- AreaPOI 7112 "Crystal Chambers" (-5336.75, 1127.82, 425.59) = the middle ring
-- AreaPOI 7115 "Sindragosa's Lament" (-5318.85, 1097.99, 339.55) = the bottom ring
-- AreaPOI 7114 "Mausoleum of Legends" (-5271.79, 804.27, 388.81) = the south wing, lower level
-- AreaPOI 7111 "Mausoleum of Legends" (-5350.13, 1017.86, 508.00) = the top ring
-- AreaPOI 7113 "The Infinity Seal" (-5243.23, 733.70, 430.80) = the south wing, upper level
-- AreaPOI 7109 "Crystal Chambers" (-5079.27, 1202.88, 556.27) = the entrance hall
-- AreaPOI 7110 "The Arcane Conservatory" (-5071.29, 1193.59, 555.93) = the entrance hall
-- AreaPOI 7116 "The Arcane Conservatory" (-5364.33, 1035.76, 157.72) = the shaft floor
-- Every one of those eight points lies ON a navmesh polygon within 1.2 yd
-- of the z it states, i.e. they are floor points, not map-art labels: e.g.
-- 7114's 388.81 against the 389.05 surface at its (x,y), 7115's 339.55
-- against 340.52, 7111's 508.00 against 508.38. Independent corroboration
-- of what each prop does, from the client's own addon that names all nine

DELETE FROM `smart_scripts` WHERE `source_type`=0 AND `entryorguid` IN (194712, 194713, 194714, 194715);
INSERT INTO `smart_scripts` (`entryorguid`, `source_type`, `id`, `link`, `event_type`, `event_param1`, `action_type`, `action_param1`, `action_param_string`, `target_type`, `target_param_string`, `target_x`, `target_y`, `target_z`, `target_o`, `comment`) VALUES
(194712, 0, 0, 0, 62, 29009, 62, 2515, '', 16, '', -5336.9, 1004.59, 425.67, 1.6221, 'Book of Translocation (top ring) - On Gossip Option 0 Selected - Teleport the invoker\'s party to the middle ring of the Crystal Chambers'),
(194713, 0, 0, 0, 62, 29011, 62, 2515, '', 16, '', -5336.72, 952.38, 426.69, 5.236, 'Book of Translocation (middle ring) - On Gossip Option 0 Selected - Teleport the invoker\'s party to the Mausoleum of Legends entrance'),
(194714, 0, 0, 0, 62, 29012, 62, 2515, '', 16, '', -5312.38, 1066.58, 340.53, 3.1987, 'Book of Translocation (Mausoleum of Legends) - On Gossip Option 0 Selected - Teleport the invoker\'s party to the bottom ring of the Crystal Chambers'),
(194715, 0, 0, 0, 62, 29013, 62, 2515, '', 16, '', -5318.85, 1097.99, 339.55, 4.1423, 'Book of Translocation (bottom ring) - On Gossip Option 0 Selected - Teleport the invoker\'s party to Sindragosa\'s Lament');
