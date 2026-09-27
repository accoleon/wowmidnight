-- ---------------------------------------------------------------------------
-- The `no_starter` triage rows that are still open after the gameobject-starter
-- work (roadmap item 105): the quests whose *relation* is missing.
--
-- 25 `no_starter` rows were open. They split by what their `detail` says and by
-- whose gap it is; this file carries only the ones that are the world data's:
--
--   13661 Heartfelt Appreciation   creature_queststarter -- no source of any kind
--   26598 The Heart of Mokk        creature_queststarter -- no source of any kind
--   26296 Evidence Collection      creature_queststarter -- the accept marker is
--                                  on the NPC, but TDB has no starter row
--   26617 An Old Sea Dog           creature_loot_template -- the start item's
--                                  dropper has no loot row at all
--
-- Evidence tags, as in 2026_09_26_01_world_quest_relations.sql:
--   [G] the Zygor guide the bots compile their route from, quoted with file line
--       (client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/...):
--       the `talk <NPC>##<entry>` / `kill <NPC>##<entry>` step the accept line
--       belongs to is what names the NPC;
--   [C] the client's own data, read with dev-tools/wowdb2 (`quest <id>` prints
--       the ItemSparse.StartQuestID / SPELL_EFFECT_QUEST_START rows, `item <id>`
--       the name);
--   [W] wowhead / warcraft.wiki.gg (the item's "drops from", the quest's
--       "Starts at");
--   [L] this world DB: `creature_questender` (who *turns the quest in*),
--       `quest_poi`/`quest_poi_points` (the client's accept marker, Idx1 = 0,
--       ObjectiveIndex = -1), `creature`/`creature_template` (the spawn and its
--       NPC flags), and `characters.bot_problematic_quests` (the triage row,
--       with the compiled route index it was recorded at).
--
-- All statements are idempotent (each DELETE removes exactly what the INSERT
-- below adds).
--
-- ===========================================================================
-- WHAT IS *NOT* HERE, DELIBERATELY
-- ===========================================================================
-- 1. 123 / 26252 / 26353 / 26519 -- item-started quests (`ItemSparse.StartQuestID`
--    on a looted item, [C]), 13 ledger rows / 111 hits: the biggest bucket, and
--    *not* a missing relation. Every one of them has a `|tip You will
--    automatically accept a quest upon looting this item` accept line whose item
--    drops from a creature the same guide step kills ([G]):
--      123   item 1307  Gold Pickup Schedule      off James Clark (13159) [G 570/573]
--      26252 item 57935 Harvest Watcher Heart     off Harvest Watcher (114) [G 1290]
--      26353 item 1357  Captain Sanders' Treasure Map   off the STV murlocs [G 1540]
--      26519 item 58898 Dirt-Stained Scroll       off Redridge Basher/Mystic/Alpha/Drudger [G 1726]
--    Their loot rows exist with QuestRequired = 0, so roadmap item 54 ("an item
--    that starts a quest is a quest source", ae91169c5d) already reaches them:
--    `BotQuestMgr::UseItemQuestSource` hunts `GetItemSourceCreatures(item,
--    withoutQuest = true)` and writes nothing while the hunt runs. The rows are
--    therefore frozen pre-item-path records whose text ("no creature_queststarter
--    row and no gameobject_queststarter row", no item clause) is from the writer
--    before `DescribeMissingStarter` learned about items -- and their `last_seen`
--    stops at the promote that brought that code in. Re-proved A/B on the slice
--    stack: a level-30 bot parked on 26353's accept step (compiled index 205)
--    with the map not in its bags starts hunting murlocs and writes no ledger row.
--
-- 2. 65995 The Obsidian Citadel -- item-started too ([C]: item 193874 `Qalashi
--    Plans`, [G ZygorLevelingCommonDRAGON.lua:1629-1631]: `kill Meatgrinder
--    Sotok##186777` then `collect Qalashi Plans##193874`), and no loot table
--    hands 193874 out, so the item path reports it as a no-drop-source defect.
--    Not fixed here because its dropper, Meatgrinder Sotok (186777), has **no
--    spawn** in this DB (world.creature has no row for it) and neither has the
--    rest of the Waking Shores set (see the header of
--    2026_09_26_01_world_quest_relations.sql); a loot row for an unspawned
--    creature changes nothing. Same bucket as the `no_drop_source` work.
--
-- 3. 72267 / 72268 / 72269 (Ohn'ahran Plains / Azure Span / Thaldraszus) --
--    no `ItemSparse.StartQuestID` and no `SPELL_EFFECT_QUEST_START` row ([C]),
--    no creature/gameobject starter or ender ([L]), and 72267/72268's accept
--    marker has no creature within 200 yd of it ([L]) -- nothing to author a
--    relation from. 72269's marker does sit 1.4 yd from a QUESTGIVER-flagged
--    NPC, Unatos (193015), but he starts only 72406 and ends nothing, and the
--    guide accepts all three at one shared point (`The Waking Shores/0
--    76.52,34.23`, 3 000+ yd from Unatos), which reads as the campaign's
--    zone-select step rather than an NPC interaction -- left to the user.
-- ---------------------------------------------------------------------------

-- ===========================================================================
-- 1) Creature quest starters for the two quests with no source of any kind.
--    Both NPCs are QUESTGIVER-flagged ([L] creature_template.npcflag & 2),
--    spawned exactly on the client's accept marker ([L] quest_poi; 0.5 and
--    0.6 yd), named by the guide's own `talk` step ([G]) -- and both have
--    **zero** rows in creature_queststarter for *any* quest, which is the
--    "one row lost" signature rather than an NPC that gives nothing.
-- ===========================================================================

DELETE FROM `creature_queststarter` WHERE `quest` IN (13661, 26598);
INSERT INTO `creature_queststarter` (`id`, `quest`, `VerifiedBuild`) VALUES
(1153, 13661, 45745), -- 13661 Heartfelt Appreciation: Torren Squarejaw [G ZygorLevelingAllianceCATA.lua:1149-1150 'talk Torren Squarejaw##1153' + 'accept Heartfelt Appreciation##13661 |goto Loch Modan/0 37.21,46.37'; [L] quest_poi BlobIndex 0 accept marker 0.5 yd from his spawn (-5340.5,-3020.2); [L] he ends 13655-13661; [C] `wowdb2 quest 13661` = none -- no item and no spell starts it, so an NPC is the only possible source]
(1449, 26598, 45745); -- 26598 The Heart of Mokk: Witch Doctor Unbagwa [G ZygorLevelingAllianceCATA.lua:4029-4031 'talk Witch Doctor Unbagwa##1449' (|tip Inside the small cave) + 'accept The Heart of Mokk##26598 |goto The Cape of Stranglethorn/0 54.18,46.44'; [L] accept marker 0.6 yd from his spawn (-13738.5,-29.7); [L] he ends 349 and 26598; [C] `wowdb2 quest 26598` = none]

-- ===========================================================================
-- 2) Quest 26296 "Evidence Collection": the giver is the NPC the client's own
--    accept marker sits on -- Captain Alpert, 0.2 yd from it, who already
--    starts 26295/26297/26319 and ends 26292/26295/26296/26297 ([L]). TDB has
--    his three neighbours and lost the row for the quest in the middle of the
--    run. [W] warcraft.wiki.gg/wiki/Evidence_Collection lists `[Red Bandana]`
--    as the required item and Captain Alpert as the quest's start.
--    Deliberately NOT touched: the `creature_loot_template` row that gives the
--    start item 58117 its QuestRequired = 1 (Moonbrook Thug 42677) -- with the
--    relation restored the bot accepts from Alpert and the bandanas are
--    ordinary quest drops, which is what that flag is for.
-- ===========================================================================

DELETE FROM `creature_queststarter` WHERE `quest` = 26296;
INSERT INTO `creature_queststarter` (`id`, `quest`, `VerifiedBuild`) VALUES
(42425, 26296, 45745); -- 26296 Evidence Collection: Captain Alpert [L quest_poi Idx1 0 ObjIdx -1 (-10896,1543) == his spawn (-10896.2,1543.1); L creature_queststarter already has (42425,26295/26297/26319); L creature_questender has (42425,26292/26295/26296/26297); W the wiki infobox names him as the quest's start]

-- ===========================================================================
-- 3) Quest 26617 "An Old Sea Dog": the quest is started by the item
--    `Weather-Beaten Coin##59143` (`ItemSparse.StartQuestID`, [C]) and no loot
--    table in this DB hands 59143 out -- creature_loot_template,
--    gameobject_loot_template and reference_loot_template are all empty for it,
--    so `UseItemQuestSource` can only report `no_starter` ("no drop source").
--    The dropper is the creature the guide's own step kills, and two
--    independent sources name it:
--      [G] ZygorLevelingAllianceCATA.lua:4165-4167
--            kill "Good-Boy" Bruce##43454
--            collect Weather-Beaten Coin##59143 |n
--            |tip You will automatically accept a quest upon looting this item.
--      [W] wowhead item=59143 / warcraft.wiki.gg/wiki/Weather-Beaten_Coin:
--            "The Weather-Beaten Coin drops from 'Good-Boy' Bruce in the Cape
--             of Stranglethorn."
--    Bruce (43454) is spawned at the guide's accept point (-14127.9,477.3), is
--    faction 119 (Bloodsail, hostile to a player) and ends nothing -- he is the
--    dropper, not a giver, so this is a loot row and not a relation.
--    Chance is left at 100: the guide kills him for it as the quest's first
--    step and the item is Unique and quest-bound; nothing here survives on a
--    drop-rate guess.
-- ===========================================================================

DELETE FROM `creature_loot_template` WHERE `Entry` = 43454 AND `Item` = 59143;
INSERT INTO `creature_loot_template`
(`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`) VALUES
(43454, 0, 59143, 100, 0, 1, 0, 1, 1, 'Weather-Beaten Coin: An Old Sea Dog (26617) [G ZygorLevelingAllianceCATA.lua:4165-4167, W wowhead item=59143]');
