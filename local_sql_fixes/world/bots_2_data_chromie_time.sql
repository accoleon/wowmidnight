-- Chromie Time (Timewalking Campaigns) world data.
-- Ported from the StefalWoW fork's `sql/custom/world/Systems/ChromieTime_world.sql` and re-verified
-- against THIS client build (12.1.0.69875) by listing the store the server actually loads
-- (`.chromietime list`):
-- id mask content tuning era
-- 5 0x009 1702 Cataclysm (mask includes the Classic bit)
-- 6 0x002 1700 The Burning Crusade
-- 7 0x004 1701 Wrath of the Lich King
-- 8 0x010 1703 Mists of Pandaria
-- 9 0x020 1704 Warlords of Draenor
-- 10 0x040 1705 Legion
-- 14 0x100 2570 Shadowlands
-- 15 0x080 776 Battle for Azeroth
-- 16 0x200 2907 Dragonflight
-- (Do not read the ids out of `data/dbc/enUS/UIChromieTimeExpansionInfo.db2` with an ad-hoc WDC5
-- reader: that file carries no ID column, so the loader takes it from the file's own id table and a
-- naive reader reports different numbers. The list above is what `sUIChromieTimeExpansionInfoStore`
-- holds; a wrong id is rejected at load with "has non existing UiChromieTimeExpansionInfo id in
-- value1" in logs/worldserver/DBErrors.log.)
-- CONDITION_CHROMIE_TIME (61) compares `ActivePlayerData.UiChromieTimeExpansionID` against
-- ConditionValue1; 0 means "any timeline". Source type 25 = CONDITION_SOURCE_TYPE_TERRAIN_SWAP
-- (all rows of one swap are ANDed), 15 = CONDITION_SOURCE_TYPE_GOSSIP_MENU_OPTION.
-- The file is idempotent (DELETE of exactly what is inserted, then INSERT), so editing it
-- re-applies it on the next worldserver start, like every other local fix.
-- What is NOT here, deliberately:
-- * the fork's phase 16439/16440 (Dragonflight capital phasing): neither id exists in this
-- client's Phase.db2, so those rows would be dead data;
-- * their Orgrimmar Chromie spawn and creature_text set: this TDB already spawns Chromie
-- (167032, guid 8000063, Stormwind) and binds it to gossip menu 25426;
-- * the Timewalking *information* submenu (GossipOptionID 109278): its ActionMenuID is unmined,
-- so it is left out rather than shipped pointing nowhere.
-- The GossipNpcOptionID of the two timeline options is this client's own data, decoded from
-- data/dbc/enUS/GossipNPCOption.db2: record 32282 has GossipNpcOption 40 (ChromieTimeNpc) with
-- GossipOptionID 51901, and record 31216 has the same GossipNpcOption with GossipOptionID 51902.
-- That is the link that makes the client answer the option with its timeline UI (the server
-- replies with SMSG_GOSSIP_OPTION_NPC_INTERACTION carrying the id). Note the ids are the DB2's
-- *record* ids (the file's 12-byte records carry no ID column; take them from the file's id
-- table/position, not from the first data field, which is the GossipNpcOption value 40 for both).
-- Terrain swaps: an era its timeline must NOT show.
-- Each swap keeps the conditions TDB already has for it (faction, quest, player
-- condition, level); these rows AND "not while in that timeline" onto them, which
-- is what makes a levelling character in the TBC timeline see the pre-Cataclysm
-- and pre-WoD version of the zone.
-- Blasted Lands WoD terrain (1190)
-- Silithus: The Wound (1817): not active for any pre-BfA timeline
-- Stormwind Gunship Pandaria Start (1066): not active for pre-MoP timelines
-- Orgrimmar Gunship Pandaria Start (1074): not active for pre-MoP timelines
-- Twilight Highlands Dragonmaw Port (736): not active for pre-Cata timelines
-- Mount Hyjal default terrain (719): not active for pre-Cata timelines
-- Chromie (167032) - gossip menu 25426, which this TDB already binds to her
-- (creature_template_gossip) and for which it ships the menu text. The menu had
-- no options, so the timeline UI was unreachable.
-- OptionNpc 40 = ChromieTimeNpc: the server opens a ChromieTime player
-- interaction and the client answers with CMSG_CHROMIE_TIME_SELECT_EXPANSION.
-- Option 2 ("return to the present") is the plain deselect, handled by the
-- npc_chromie_timewalking script (ScriptName binding below).
-- 51901 - while NOT in a timeline ("Select a timeline.")
-- 51902 - while in one ("Select a different timeline.")
-- 51903 - while in one (deselect)
-- State-dependent visibility: the "select" option only while no timeline is active,
-- the two others only while one is (SourceGroup = MenuID, SourceEntry = OptionID).
-- The deselect option is handled server-side (SetChromieTime(0)).

DELETE FROM `conditions` WHERE `SourceTypeOrReferenceId`=15 AND `SourceGroup`=25426 AND `SourceEntry` IN (0, 1, 2);
DELETE FROM `conditions` WHERE `SourceTypeOrReferenceId`=25 AND `SourceGroup`=0 AND `SourceId`=0 AND `ElseGroup`=0 AND `ConditionTypeOrReference`=61 AND `ConditionTarget`=0 AND `ConditionValue2`=0 AND `ConditionValue3`=0 AND `ConditionStringValue1`='' AND (`SourceEntry`, `ConditionValue1`) IN ((719, 6), (719, 7), (736, 6), (736, 7), (1066, 5), (1066, 6), (1066, 7), (1074, 5), (1074, 6), (1074, 7), (1190, 5), (1190, 6), (1190, 7), (1817, 5), (1817, 6), (1817, 7), (1817, 8), (1817, 9), (1817, 10));
INSERT INTO `conditions` (`SourceTypeOrReferenceId`, `SourceGroup`, `SourceEntry`, `SourceId`, `ElseGroup`, `ConditionTypeOrReference`, `ConditionTarget`, `ConditionValue1`, `ConditionValue2`, `ConditionValue3`, `ConditionStringValue1`, `NegativeCondition`, `Comment`) VALUES
(15, 25426, 0, 0, 0, 61, 0, 0, 0, 0, '', 1, 'Chromie: "Select a timeline" only while not in Chromie Time'),
(15, 25426, 1, 0, 0, 61, 0, 0, 0, 0, '', 0, 'Chromie: "Select a different timeline" only while in Chromie Time'),
(15, 25426, 2, 0, 0, 61, 0, 0, 0, 0, '', 0, 'Chromie: "Return to the present" only while in Chromie Time'),
(25, 0, 719, 0, 0, 61, 0, 6, 0, 0, '', 1, 'Mount Hyjal terrain: not active in TBC Chromie Time'),
(25, 0, 719, 0, 0, 61, 0, 7, 0, 0, '', 1, 'Mount Hyjal terrain: not active in WotLK Chromie Time'),
(25, 0, 736, 0, 0, 61, 0, 6, 0, 0, '', 1, 'Twilight Highlands Dragonmaw Port terrain: not active in TBC Chromie Time'),
(25, 0, 736, 0, 0, 61, 0, 7, 0, 0, '', 1, 'Twilight Highlands Dragonmaw Port terrain: not active in WotLK Chromie Time'),
(25, 0, 1066, 0, 0, 61, 0, 5, 0, 0, '', 1, 'Stormwind Gunship MoP terrain: not active in Cataclysm Chromie Time'),
(25, 0, 1066, 0, 0, 61, 0, 6, 0, 0, '', 1, 'Stormwind Gunship MoP terrain: not active in TBC Chromie Time'),
(25, 0, 1066, 0, 0, 61, 0, 7, 0, 0, '', 1, 'Stormwind Gunship MoP terrain: not active in WotLK Chromie Time'),
(25, 0, 1074, 0, 0, 61, 0, 5, 0, 0, '', 1, 'Orgrimmar Gunship MoP terrain: not active in Cataclysm Chromie Time'),
(25, 0, 1074, 0, 0, 61, 0, 6, 0, 0, '', 1, 'Orgrimmar Gunship MoP terrain: not active in TBC Chromie Time'),
(25, 0, 1074, 0, 0, 61, 0, 7, 0, 0, '', 1, 'Orgrimmar Gunship MoP terrain: not active in WotLK Chromie Time'),
(25, 0, 1190, 0, 0, 61, 0, 5, 0, 0, '', 1, 'Blasted Lands WoD terrain: not active in Cataclysm Chromie Time'),
(25, 0, 1190, 0, 0, 61, 0, 6, 0, 0, '', 1, 'Blasted Lands WoD terrain: not active in TBC Chromie Time'),
(25, 0, 1190, 0, 0, 61, 0, 7, 0, 0, '', 1, 'Blasted Lands WoD terrain: not active in WotLK Chromie Time'),
(25, 0, 1817, 0, 0, 61, 0, 5, 0, 0, '', 1, 'Silithus Wound terrain: not active in Cataclysm Chromie Time'),
(25, 0, 1817, 0, 0, 61, 0, 6, 0, 0, '', 1, 'Silithus Wound terrain: not active in TBC Chromie Time'),
(25, 0, 1817, 0, 0, 61, 0, 7, 0, 0, '', 1, 'Silithus Wound terrain: not active in WotLK Chromie Time'),
(25, 0, 1817, 0, 0, 61, 0, 8, 0, 0, '', 1, 'Silithus Wound terrain: not active in Mists of Pandaria Chromie Time'),
(25, 0, 1817, 0, 0, 61, 0, 9, 0, 0, '', 1, 'Silithus Wound terrain: not active in Warlords of Draenor Chromie Time'),
(25, 0, 1817, 0, 0, 61, 0, 10, 0, 0, '', 1, 'Silithus Wound terrain: not active in Legion Chromie Time');

DELETE FROM `gossip_menu_option` WHERE `MenuID`=25426;
INSERT INTO `gossip_menu_option` (`MenuID`, `GossipOptionID`, `OptionID`, `OptionNpc`, `OptionText`, `GossipNpcOptionID`) VALUES
(25426, 51901, 0, 40, '|cFF0000FF(Recommended)|r Select a timeline.', 32282),
(25426, 51902, 1, 40, 'Select a different timeline.', 31216),
(25426, 51903, 2, 0, 'I\'d like to return to the present timeline, Chromie.', NULL);
