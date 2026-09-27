-- =====================================================================
-- Roadmap item 157 - The Azure Vault (map 2515): the four remaining
-- gossiping `Book of Translocation` props are dead, exactly as item 141
-- found the first one.  Reuses item 141's shape verbatim (see
-- 2026_09_27_09_world_azure_vault_translocation_book.sql).
--
-- REPORTED BY THE USER 2026-09-27: "the Book of Translocation on the top
-- ring of the Crystal Chambers in Azure Vault says it should teleport the
-- party to the middle ring, but clicking the gossip 'Proceed onward.'
-- does not do anything. the fix should be similar to the previous one that
-- teleported us to the top ring."
--
-- WHAT IS WRONG (measured on the live DB)
-- ---------------------------------------
-- `world.creature_template_gossip` binds five entries to five menus, each
-- with exactly one `gossip_menu_option` row (`OrderIndex` 0, text
-- 'Proceed onward.', `GossipNpcOptionID`/`SpellID`/`ActionMenuID`/
-- `ActionPoiID` all empty, `BoxMoney` 0 - an option with no action of any
-- kind), and only 194602 (item 141) has `AIName = 'SmartAI'`:
--
--   entry  menu  spawns on 2515  z of its spawns            state
--   194602 28961 1               511.08                     SmartAI  (item 141)
--   194712 29009 3               509.26/509.38/509.42       AIName ''
--   194713 29011 1               425.67                     AIName ''
--   194714 29012 1               344.55                     AIName ''
--   194715 29013 3               340.51/340.52/340.53       AIName ''
--   194618  (none) 1             508.08                     cosmetic
--   195432 (none) 1              426.69                     cosmetic
--   195434 (none) 1              426.34                     cosmetic
--   199545 (none) 1              339.63                     cosmetic
--
-- With `AIName` empty no `smart_scripts` row of the entry can run
-- (`SmartScriptMgr.cpp:113` skips rows whose creature is not `SmartAI`),
-- so the option has nothing to do - the reported "clicking does nothing".
--
-- EACH BOOK'S OWN DESTINATION, FROM ITS OWN TEXT (the item-141 chain:
-- creature_template_gossip -> gossip_menu -> npc_text -> broadcast_text;
-- `npc_text` holds only the BroadcastTextID, the sentence itself is in
-- the client's `hotfixes.broadcast_text`):
--
--   entry  menu   npc_text  broadcast_text  sentence
--   194712 29009  590027    228160          "The runes in this book suggest it can take you to the middle ring
--                                            within the Crystal Chambers."
--   194713 29011  590028    228350          "The runes in this book suggest it can take you to the Mausoleum of
--                                            Legends Entrance."
--   194714 29012  590029    228351          "The runes in this book suggest it can take you to the bottom ring
--                                            within the Crystal Chambers."
--   194715 29013  590030    228354          "The runes in this book suggest it can take you to Sindragosa's Lament."
--   (194602 28961 590026    228162          "... to the top ring within the Crystal Chambers." - item 141)
--
-- THE RINGS AND THE OTHER TWO NAMES, MEASURED (map 2515)
-- ------------------------------------------------------
-- Clustering the client's own navmesh (`data/mmaps/2515_*.mmtile`, area 11
-- = NAV_AREA_GROUND, 5894 polygons) into walkable surfaces by height gives
-- four floors inside the Crystal Chambers shaft (x -5404..-5170, y 960..1240):
--
--   z 507.8..519.7   top ring        (the item-141 destination at z 509.26)
--   z 424.8..434.3   middle ring
--   z 339.3..348.8   bottom ring
--   z 158.0..176.6   shaft floor (Umbrelskul's arena)
--
-- The two names that are not rings are in the client's own data as map
-- labels - `data/dbc/enUS/AreaPOI.db2`, the pins the dungeon map draws
-- (read positionally: the file's layout hash 0xA8930CBB matches the core's
-- own `AreaPOIMeta`, DB2Metadata.h:808, which the core never loads):
--
--   AreaPOI 7112 "Crystal Chambers"      (-5336.75, 1127.82, 425.59)  = the middle ring
--   AreaPOI 7115 "Sindragosa's Lament"   (-5318.85, 1097.99, 339.55)  = the bottom ring
--   AreaPOI 7114 "Mausoleum of Legends"  (-5271.79,  804.27, 388.81)  = the south wing, lower level
--   AreaPOI 7111 "Mausoleum of Legends"  (-5350.13, 1017.86, 508.00)  = the top ring
--   AreaPOI 7113 "The Infinity Seal"     (-5243.23,  733.70, 430.80)  = the south wing, upper level
--   AreaPOI 7109 "Crystal Chambers"      (-5079.27, 1202.88, 556.27)  = the entrance hall
--   AreaPOI 7110 "The Arcane Conservatory" (-5071.29, 1193.59, 555.93) = the entrance hall
--   AreaPOI 7116 "The Arcane Conservatory" (-5364.33, 1035.76, 157.72) = the shaft floor
--
-- Every one of those eight points lies ON a navmesh polygon within 1.2 yd
-- of the z it states, i.e. they are floor points, not map-art labels: e.g.
-- 7114's 388.81 against the 389.05 surface at its (x,y), 7115's 339.55
-- against 340.52, 7111's 508.00 against 508.38.  Independent corroboration
-- of what each prop does, from the client's own addon that names all nine
-- `Book of Translocation` spawns (`client/_retail_/Interface/AddOns/
-- LittleWigs_Dragonflight/TheAzureVault/Trash.lua:9-17`):
--   194602 "Proceed to Upper Chambers"   194618 "Return from Upper Chambers"
--   194712 "Proceed to Middle Chambers"  195434 "Return from Middle Chambers"
--   194713 "Proceed to Mausoleum of Legends" 195432 "Return from Mausoleum of Legends"
--   194714 "Proceed to Lower Chambers"   199545 "Return from Lower Chambers"
--   194715 "Proceed to Crystal Chambers"
-- i.e. the three rings are Upper/Middle/Lower Chambers, the Mausoleum of
-- Legends is a separate place, and 194712/194713/194714 proceed downward
-- in exactly the order their own gossip text names.
--
-- THE DESTINATION OF EACH ROW, AND WHY
-- ------------------------------------
-- Same rule item 141 used: the arrival point is a position the client
-- itself placed in the destination area (a `Book of Translocation` spawn,
-- or - where the book's own text names a place rather than a ring - the
-- client's own map label for that name), and every one of the four carries
-- the floor height of its surface rather than a computed one:
--
--   194712 -> middle ring: the position of the middle-ring book the client
--             placed there (world.creature guid 9001906, entry 194713, the
--             book that offers the NEXT leg - exactly the relationship
--             item 141 used for the top ring, whose arrival is the position
--             of this book's own spawn 9002007):
--             (-5336.90, 1004.59, 425.67).  Navmesh surface at that (x,y):
--             425.72.  Text matched, geometry matched (middle ring).
--
--   194713 -> "the Mausoleum of Legends Entrance".  The Mausoleum of
--             Legends is the south wing (x -5421..-5207, y 710..962): the
--             client labels two of its floors "Mausoleum of Legends"
--             (AreaPOI 7114 at z 388.81, and 7111 at z 508.00 on the top
--             ring) and its own return book for that area, 195432 "Return
--             from Mausoleum of Legends", stands in the SAME navmesh
--             component as the 7114 pin (a 405-polygon surface spanning
--             z 373.89..434.58) at its northern (shaft-facing) edge.  The
--             7111 pin was rejected: the top ring is 194602's own
--             destination ("Proceed to Upper Chambers"), it is 82 yd
--             ABOVE this book's ring, and the tour these props describe
--             runs downward (LittleWigs' own names for the four proceeding
--             books).  The destination written here is the wing's
--             shaft-facing edge, at the arrival side of the Mausoleum,
--             i.e. its entrance: the position of the client's own
--             Mausoleum book, spawn of entry 195432 at
--             (-5336.72, 952.38, 426.69).  Navmesh surface there: 427.14.
--
--   194714 -> bottom ring, the position of the client's bottom-ring book
--             (entry 194715, the book that offers the NEXT leg - it stands
--             on the bottom ring and its own text names Sindragosa's
--             Lament), spawn guid 9002015:
--             (-5312.38, 1066.58, 340.53).  Navmesh surface: 340.29.
--             Text matched, geometry matched (bottom ring).
--
--   194715 -> "Sindragosa's Lament", the client's own label for that exact
--             name (AreaPOI 7115) at (-5318.85, 1097.99, 339.55), on the
--             bottom ring's north-east patch (a separate navmesh surface
--             from the three patches the 194715 spawns stand on, so the
--             teleport is a real move of ~33 yd, not a no-op).  Navmesh
--             surface: 340.52.
--
-- Orientation: the two ring arrivals face the Crystal Chambers' shaft
-- centre (-5340, 1065), which is item 141's own convention and points
-- into the chamber; the Mausoleum arrival faces the Mausoleum's own
-- centre (the south wing's centroid, -5270, 837), i.e. into the room it
-- lands in rather than back out at the middle ring.
--
-- WHAT COULD NOT BE DETERMINED, STATED RATHER THAN AVERAGED
-- ---------------------------------------------------------
-- * 194713's word "Entrance" is not in any client data as a coordinate:
--   the client labels two floors of the Mausoleum area with that name
--   (7111, 7114) and neither is called an entrance.  The row above sends
--   the party to the area's shaft-facing edge, which is where the client's
--   own Mausoleum book stands; landing anywhere inside that 405-polygon
--   surface would satisfy the text, the edge satisfies "entrance" as well.
-- * 194715's named destination lies at the SAME ring height as the three
--   spawns of the book itself (z 339.5 against 340.5), just on the next
--   patch of the bottom ring; that is what the only client mention of
--   "Sindragosa's Lament" says.  LittleWigs calls this leg "Proceed to
--   Crystal Chambers", and the shaft it names is the one the book already
--   stands in, so the two disagree and the gossip text (Sindragosa's
--   Lament) is what is implemented, with the client's own label for that
--   name as the coordinate.
-- * `Sindragosa's Lament` is not an `AreaTable` name in this client build
--   (grep of all 9986 `AreaTable` rows), and neither is "Mausoleum of
--   Legends"; both exist only as `AreaPOI` labels, which is why the pins
--   above are the coordinate source.
--
-- NOT TOUCHED: 194618, 195432, 195434 and 199545 stay exactly as they are.
-- They have `npcflag` 1 and NO `creature_template_gossip` row at all, so
-- right-clicking them opens nothing (item 142's audit; re-read on the live
-- DB for this item).  They are the client's "Return from ..." copies of
-- the four proceeding books; giving them menus would be new content, not
-- this report.  No spawn, gossip or menu row changes in this file.
--
-- Idempotent: the UPDATE is an absolute assignment per entry and the
-- DELETE removes exactly the rows of these four entries (source_type 0)
-- before the INSERT re-adds them, so a re-run restores the same four rows.
-- The map had no `smart_scripts` row for any of the four before this file
-- (checked on the live DB), so the DELETE cannot reach anything else.
-- =====================================================================

UPDATE `creature_template` SET `AIName` = 'SmartAI' WHERE `entry` IN (194712, 194713, 194714, 194715);

DELETE FROM `smart_scripts` WHERE `entryorguid` IN (194712, 194713, 194714, 194715) AND `source_type` = 0;
INSERT INTO `smart_scripts`
(`entryorguid`, `source_type`, `id`, `link`, `Difficulties`,
 `event_type`, `event_phase_mask`, `event_chance`, `event_flags`,
 `event_param1`, `event_param2`, `event_param3`, `event_param4`, `event_param5`, `event_param_string`,
 `action_type`, `action_param1`, `action_param2`, `action_param3`, `action_param4`, `action_param5`, `action_param6`, `action_param7`, `action_param_string`,
 `target_type`, `target_param1`, `target_param2`, `target_param3`, `target_param4`, `target_param_string`,
 `target_x`, `target_y`, `target_z`, `target_o`, `comment`)
VALUES
-- 194712: "...take you to the middle ring within the Crystal Chambers." (broadcast_text 228160)
(194712, 0, 0, 0, '',
 62, 0, 100, 0,
 29009, 0, 0, 0, 0, '',
 62, 2515, 0, 0, 0, 0, 0, 0, '',
 16, 0, 0, 0, 0, '',
 -5336.90, 1004.59, 425.67, 1.6221,
 'Book of Translocation (top ring) - On Gossip Option 0 Selected - Teleport the invoker''s party to the middle ring of the Crystal Chambers'),
-- 194713: "...take you to the Mausoleum of Legends Entrance." (broadcast_text 228350)
(194713, 0, 0, 0, '',
 62, 0, 100, 0,
 29011, 0, 0, 0, 0, '',
 62, 2515, 0, 0, 0, 0, 0, 0, '',
 16, 0, 0, 0, 0, '',
 -5336.72, 952.38, 426.69, 5.2360,
 'Book of Translocation (middle ring) - On Gossip Option 0 Selected - Teleport the invoker''s party to the Mausoleum of Legends entrance'),
-- 194714: "...take you to the bottom ring within the Crystal Chambers." (broadcast_text 228351)
(194714, 0, 0, 0, '',
 62, 0, 100, 0,
 29012, 0, 0, 0, 0, '',
 62, 2515, 0, 0, 0, 0, 0, 0, '',
 16, 0, 0, 0, 0, '',
 -5312.38, 1066.58, 340.53, 3.1987,
 'Book of Translocation (Mausoleum of Legends) - On Gossip Option 0 Selected - Teleport the invoker''s party to the bottom ring of the Crystal Chambers'),
-- 194715: "...take you to Sindragosa's Lament." (broadcast_text 228354)
(194715, 0, 0, 0, '',
 62, 0, 100, 0,
 29013, 0, 0, 0, 0, '',
 62, 2515, 0, 0, 0, 0, 0, 0, '',
 16, 0, 0, 0, 0, '',
 -5318.85, 1097.99, 339.55, 4.1423,
 'Book of Translocation (bottom ring) - On Gossip Option 0 Selected - Teleport the invoker''s party to Sindragosa''s Lament');
