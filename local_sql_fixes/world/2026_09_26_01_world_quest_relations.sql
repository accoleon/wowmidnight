-- ---------------------------------------------------------------------------
-- Quest relations named by the bot triage ledger
-- (characters.bot_problematic_quests, reasons `no_starter` / `no_drop_source`).
--
-- Every role restored below is taken from evidence, never guessed; each row
-- carries the evidence that names it:
--   [G] the Zygor guide the bots compile their route from
--       (client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/...)
--       -- the `talk <NPC>##<entry>` / `click <GO>##<entry>` step that the
--       accept line belongs to, quoted with its file line;
--   [F] the fork's own world data (third-party-cores/stefalwow/sql/custom/world/...) -- its
--       hand-written fix rows and its Waking Shores spawn set, which give the
--       same NPC entry with exact coordinates;
--   [L] the live world DB (quest_template / quest_poi / creature_template /
--       creature / characters.bot_problematic_quests) -- the cross-check quoted
--       as "accept point (x,y)": that is the world coordinate the triage row
--       itself resolved from the guide's coordinate, and it lands on the fork
--       spawn quoted next to it.
--
-- All statements are idempotent: each DELETE removes exactly the rows its
-- INSERT below adds, so re-applying the file (or editing it) is safe.
--
-- ===========================================================================
-- WHAT IS *NOT* HERE, DELIBERATELY
-- ===========================================================================
-- 1. Quests whose starter is an ITEM, not an NPC -- adding a creature or
--    gameobject relation for them would be invented data:
--      123  The Collector                -> loot `Gold Pickup Schedule##1307`
--                                           off James Clark (13159) [G 570]
--      26252 Heart of the Watcher        -> loot `Harvest Watcher Heart##57935`
--                                           off Harvest Watcher (114) [G 1292]
--                                           (quest_template.StartItem = 57935)
--      26296 Evidence Collection         -> loot `Red Bandana##58117` off
--                                           Moonbrook Thug (42677) [G 1425]
--      26353 Captain Sanders' Hidden...  -> loot + use `Captain Sanders'
--                                           Treasure Map##1357` [G 1540/1543]
--      26519 He Who Controls the Ettins  -> loot `Dirt-Stained Scroll##58898`
--                                           [G 1726] (ender is already the
--                                           gameobject `Ettin Control Orb` 204351)
--      65995 The Obsidian Citadel        -> loot `Qalashi Plans##193874` off
--                                           Meatgrinder Sotok (186777) [G 1631]
--                                           (quest_template.StartItem = 193874)
--    These need the bot to accept a quest from a looted/used start item; they
--    are framework work, not a missing relation.
--
-- 2. 72267 / 72268 / 72269 (Ohn'ahran Plains / Azure Span / Thaldraszus):
--    [G 1057-1059] accept them by `click Scouting Map`, but this DB has four
--    `Scouting Map` templates -- 356875, 358820, 364867, 365168 -- all
--    GAMEOBJECT_TYPE_GENERIC (5), none spawned, and the fork's
--    TheWakingShores_OSpawns.sql has no Scouting Map row either. Neither the
--    entry nor a source the core would accept (it only allows
--    GAMEOBJECT_TYPE_QUESTGIVER) can be established -> left to the user.
--
-- 3. No spawn is added. Every NPC below exists in `creature_template` but has
--    NO row in `world.creature`: the Waking Shores spawn set lives in the
--    fork's TheWakingShores_Spawns.sql (quoted per row as [F]) and has not been
--    ported into this DB. The relations are correct on their own and go live as
--    soon as those spawns are imported; adding a lone spawn per NPC inside an
--    otherwise empty zone would only turn a clean "no relation" triage row into
--    a bot that accepts a quest whose objectives are unspawned.
-- ---------------------------------------------------------------------------

-- ===========================================================================
-- 1) Quest 26569 "Surveying Equipment": the item objective has no drop source.
--
--    world.item 58952 is `Blackrock Spyglass` (the guide's collect line is
--    `collect 5 Blackrock Spyglass##58952 |q 26569/1`, [G 1885], inside the
--    "Slay Blackrock Orcs Of Althers Mill Or Renders Camp" block) and no loot
--    table in this DB mentions it (creature_loot_template and
--    gameobject_loot_template both return nothing for Item = 58952).
--    The fork's own Redridge loot fix has exactly this row:
--      third-party-cores/stefalwow/.../RedridgeMountains/RedridgeMountains_LootInfo.sql:240-242
--        DELETE/INSERT creature_loot_template (615, 0, 58952, 55, 1, 1, 0, 1, 1, 'Blackrock Spyglass')
--    and its dropper exists here: creature 615 `Blackrock Tracker` spawns in
--    the quest's own objective area -- 27 spawns on map 0, the nearest 24 yd
--    from the centre of quest 26569's quest_poi_points cluster.
-- ===========================================================================

DELETE FROM `creature_loot_template` WHERE `Entry` = 615 AND `Item` = 58952;
INSERT INTO `creature_loot_template`
(`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`) VALUES
(615, 0, 58952, 55, 1, 1, 0, 1, 1, 'Blackrock Spyglass: Surveying Equipment (26569) [F RedridgeMountains_LootInfo.sql:240]');

-- ===========================================================================
-- 2) Creature quest starters.
--    One row per quest; the giver is the NPC whose `talk <name>##<entry>` step
--    the guide's accept line belongs to. This DB has no creature_queststarter
--    row for any of these quests, and creature_template carries each NPC with
--    exactly the guide's name/subname.
-- ===========================================================================

DELETE FROM `creature_queststarter` WHERE `quest` IN
(65118, 65120, 65992, 65996, 65997, 65998, 65999, 66001, 66101, 66112, 66114, 66825,
 66998, 67053, 67564, 68795, 69911, 69965, 70122, 70123, 70124, 70125, 70132, 70135,
 70179, 72293, 72709);

INSERT INTO `creature_queststarter` (`id`, `quest`, `VerifiedBuild`) VALUES
(193287, 65118, 69497), -- 65118 How to Glide with Your Dragon: Lord Andestrasz (Dragonriding Emissary) [G ZygorLevelingCommonDRAGON.lua:1956 'talk Lord Andestrasz##193287' at The Waking Shores/0 57.66,66.89; the triage row's resolved accept point (1813,54) == F TheWakingShores_Spawns.sql:3825 spawn of 193287 at (1813.97,54.55)]
(193287, 65120, 69497), -- 65120 How To Dive with Your Dragon: Lord Andestrasz [G ZygorLevelingCommonDRAGON.lua:1988, same step/G npc as 65118]
(186640, 65992, 69497), -- 65992 Blacktalon Intel: Wrathion (The Black Prince) [G ...DRAGON.lua:1623 'talk Wrathion##186640'; ledger accept point (3510,-640) == F ..._Spawns.sql:2716 spawn of 186640 at (3510.61,-640.04)]
(186767, 65996, 69497), -- 65996 Veteran Reinforcements: Majordomo Selistra [G ...DRAGON.lua:1649 'talk Majordomo Selistra##186767'; accept point (3611,-351) == F ..._Spawns.sql:2775 spawn of 186767 at (3610.93,-352.18)]
(190155, 65997, 69497), -- 65997 Chasing Sendrax: Caretaker Azkra [G ...DRAGON.lua:1681 'talk Caretaker Azkra##190155'; accept point (3735,267) == F ..._Spawns.sql:3040 spawn of 190155 at (3735.42,267.20); quest_poi BlobIndex 0 ObjIdx 0 QuestObjectID 187406 = Sendrax is the turn-in side]
(187406, 65998, 69497), -- 65998 Future of the Flights: Sendrax [G ...DRAGON.lua:1690 'talk Sendrax##187406'; accept point (4045,252) == F ..._Spawns.sql:3089 spawn of 187406 at (4045.02,252.47)]
(187406, 65999, 69497), -- 65999 Red in Tooth and Claw: Sendrax [G ...DRAGON.lua:1691, same step/G npc as 65998]
(187406, 66001, 69497), -- 66001 A Last Hope: Sendrax [G ...DRAGON.lua:1739 '_Next to you: talk Sendrax'; the Sendrax at that guide point (4045,252) is 187406 -- F ..._Spawns.sql:3089 spawns it there, while the other Sendrax entry 193362 spawns at the Skytop encampment (3581.51,-1455.51)]
(187257, 66101, 69497), -- 66101 From Such Great Heights: Aster Cloudgaze [G ...DRAGON.lua:1022 'talk Aster Cloudgaze##187257'; accept point (3590,-1396) == F ..._Spawns.sql:1697 spawn of 187257 at (3590.98,-1397.14)]
(187261, 66112, 69497), -- 66112 Always Be Crafting: Grun Ashbeard (Mining Trainer) [G ...DRAGON.lua:1090 'talk Grun Ashbeard##187261'; accept point (3529,-1437) == F ..._Spawns.sql:1696 spawn of 187261 at (3529.68,-1437.72)]
(186795, 66114, 69497), -- 66114 For the Benefit of the Queen: Majordomo Selistra [G ...DRAGON.lua:1778 'talk Majordomo Selistra##186795'; accept point (3722,259) == F ..._Spawns.sql:3290 spawn of 186795 at (3722.48,259.63)]
(191025, 66825, 69497), -- 66825 A Ruby Lifecalling: Lifecaller Tzadrak [G ...DRAGON.lua:1797 'talk Lifecaller Tzadrak##191025'; accept point (1445,-284) == F ..._Spawns.sql:3680 spawn of 191025 at (1444.94,-283.85)]
(188297, 66998, 69497), -- 66998 Fighting Fire with... Water: Caretaker Ventraz [G ...DRAGON.lua:1661 'talk Caretaker Ventraz##188297'; accept point (3518,-60) == F ..._Spawns.sql:2970 spawn of 188297 at (3518.67,-60.62)]
(184449, 67053, 69497), -- 67053 Give Peace a Chance: Captain Garrick (Alliance Escort) [G ...DRAGON.lua:1014 'talk Captain Garrick##184449 |only if Alliance'; accept point (3534,-1467) == F ..._Spawns.sql:1674 spawn of 184449 at (3534.29,-1467.72)]
(192498, 67564, 69497), -- 67564 Artisan's Courier: Haephesta (Ambassador of the Artisan's Consortium, Ruby Lifeshrine copy) [G ...DRAGON.lua:1916 'talk Haephesta##192498'; accept point (1741,32) == F ..._Spawns.sql:3603 spawn of 192498 at (1741.26,32.76)]
(187290, 68795, 69497), -- 68795 Dragonriding: Alexstrasza the Life-Binder [G ...DRAGON.lua:1794 'talk Alexstrasza the Life-Binder##187290'; accept point (1487,-319) == F ..._Spawns.sql:3677 spawn of 187290 at (1487.50,-319.48); quest_poi ObjIdx 0 QuestObjectID 193287 is the objective, not the giver]
(193362, 69911, 69497), -- 69911 Excuse the Mess: Sendrax [G ...DRAGON.lua:984 'talk Sendrax##193362'; accept point (3581,-1455) == F ..._Spawns.sql:1630 spawn of 193362 at (3581.51,-1455.51)]
(192438, 69965, 69497), -- 69965 Quality Assurance: Haephesta [G ...DRAGON.lua:1086 'talk Haephesta##192438'; accept point (3539,-1442) == F ..._Spawns.sql:1705 spawn of 192438 at (3539.96,-1441.94)]
(189022, 70122, 69497), -- 70122 Explorers in Peril: Toddy Whiskers [G ...DRAGON.lua:932 'talk Toddy Whiskers##189022 |only if Alliance'; the guide point (82.13,31.88) is the shipwreck landing, whose NPCs are not in the fork's Waking Shores spawn file either]
(189035, 70123, 69497), -- 70123 Primal Pests: Scalecommander Azurathel (Obsidian Warders) [G ...DRAGON.lua:936 'talk Scalecommander Azurathel##189035']
(189021, 70124, 69497), -- 70124 Practice Materials: Thaelin Darkanvil [G ...DRAGON.lua:940 'talk Thaelin Darkanvil##189021']
(187251, 70125, 69497), -- 70125 Where is Wrathion?: Toddy Whiskers [G ...DRAGON.lua:971 'talk Toddy Whiskers##187251'; accept point (3583,-1459) == F ..._Spawns.sql:1648 spawn of 187251 at (3583.72,-1459.70)]
(194076, 70132, 69497), -- 70132 Stay a While: Veritistrasz [G ...DRAGON.lua:1929 'talk Veritistrasz##194076'; accept point (1818,39) == F ..._Spawns.sql:3597 spawn of 194076 at (1818.42,39.16)]
(184452, 70135, 69497), -- 70135 Encroaching Elementals: Warlord Breka Grimaxe [G ...DRAGON.lua:1081-1083, Alliance block: 'talk Warlord Breka Grimaxe##184452 |only if Alliance'; accept point (3612,-1438) == F ..._Spawns.sql:1640 spawn of 184452 at (3612.70,-1438.44). CAVEAT: 184452 is subnamed 'Horde Escort' while quest 70135 carries the Alliance race mask (its Horde twin is 66111, which the Horde block accepts from Captain Garrick 184449) -- the guide pairs them this way, the coordinates agree, but this is the least certain row of the set]
(194525, 70179, 69497), -- 70179 A Two for One Deal: Apprentice Caretaker Zefren [G ...DRAGON.lua:1765 'talk Apprentice Caretaker Zefren##194525'; accept point (3731,311) == F ..._Spawns.sql:3038 spawn of 194525 at (3731.70,311.66)]
(193362, 72293, 69497), -- 72293 Adventuring in the Dragon Isles: Sendrax [G ...DRAGON.lua:983 'talk Sendrax##193362'; same step/NPC and accept point as 69911]
(198846, 72709, 69497); -- 72709 Funding a Treasure Hunt: Cataloger Jakes (Keeper of Renown) [G ...DRAGON.lua:989 'talk Cataloger Jakes##198846'; accept point (3551,-1452) == F ..._Spawns.sql:1664 spawn of 198846 at (3550.77,-1452.82)]

-- ===========================================================================
-- 3) Gameobject quest starter: quest 66000 "Library of Alexstrasza".
--    [G] ZygorLevelingCommonDRAGON.lua:1693-1694
--          click On the Origin of Draconic Species
--          accept Library of Alexstrasza##66000 |goto The Waking Shores/0 55.26,24.69
--    world.gameobject_template has exactly one entry with that name, 377499
--    (type 2 = GAMEOBJECT_TYPE_QUESTGIVER, so the core accepts it as a quest
--    source), and the fork spawns it at (4059.22, 246.08, 56.11) map 2444
--    (third-party-cores/stefalwow/.../TheWakingShores/TheWakingShores_OSpawns.sql:558) -- the
--    triage row's own resolved accept point for 66000 is (4059,245).
--    (The spawn itself is not ported here; see the header.)
-- ===========================================================================

DELETE FROM `gameobject_queststarter` WHERE `quest` = 66000;
INSERT INTO `gameobject_queststarter` (`id`, `quest`, `VerifiedBuild`) VALUES
(377499, 66000, 69497); -- 66000 Library of Alexstrasza: 'On the Origin of Draconic Species' (377499) [G DRAGON.lua:1693, F TheWakingShores_OSpawns.sql:558]

-- ===========================================================================
-- 4) Quest-giver flag on the restored givers.
--    UNIT_NPC_FLAG_QUESTGIVER (2) is what Player::CanInteractWithQuestGiver
--    requires for a creature quest source; the gossip flag (1) is *not* added
--    because this DB binds no gossip menu to any of these entries
--    (creature_template_gossip has no row for them), so an empty gossip window
--    would be the only result.
-- ===========================================================================

UPDATE `creature_template` SET `npcflag` = `npcflag` | 2 WHERE `entry` IN
(193287, 186640, 186767, 190155, 187406, 193362, 187257, 187261, 186795, 191025,
 188297, 184449, 192498, 192438, 187290, 189022, 189035, 189021, 187251, 194076,
 184452, 194525, 198846);
