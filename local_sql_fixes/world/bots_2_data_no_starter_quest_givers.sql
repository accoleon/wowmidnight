-- ---------------------------------------------------------------------------
-- The `no_starter` triage rows that are still open after the gameobject-starter
-- work (roadmap item 105): the quests whose *relation* is missing.
-- 25 `no_starter` rows were open. They split by what their `detail` says and by
-- whose gap it is; this file carries only the ones that are the world data''s
--                                  dropper has no loot row at all
-- Evidence tags, as in 2026_09_26_01_world_quest_relations.sql:
--   [G] the Zygor guide the bots compile their route from, quoted with file line
--       (client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/...):
--       the `talk <NPC>##<entry>` / `kill <NPC>##<entry>` step the accept line
--       belongs to is what names the NPC;
--   [C] the client''s "drops from", the quest''s accept marker, Idx1 = 0,
--       ObjectiveIndex = -1), `creature`/`creature_template` (the spawn and its
--       NPC flags), and `characters.bot_problematic_quests` (the triage row,
--       with the compiled route index it was recorded at).
-- All statements are idempotent (each DELETE removes exactly what the INSERT
-- below adds).
-- ===========================================================================
-- WHAT IS *NOT* HERE, DELIBERATELY
-- 1. 123 / 26252 / 26353 / 26519 -- item-started quests (`ItemSparse.StartQuestID`
--    on a looted item, [C]), 13 ledger rows / 111 hits: the biggest bucket, and
--    *not* a missing relation. Every one of them has a `|tip You will
--    automatically accept a quest upon looting this item` accept line whose item
--    drops from a creature the same guide step kills ([G]):
--      123   item 1307  Gold Pickup Schedule      off James Clark (13159) [G 570/573]
--      26252 item 57935 Harvest Watcher Heart     off Harvest Watcher (114) [G 1290]
--      26353 item 1357  Captain Sanders''s accept step (compiled index 205)
--    with the map not in its bags starts hunting murlocs and writes no ledger row.
-- 2. 65995 The Obsidian Citadel -- item-started too ([C]: item 193874 `Qalashi
--    Plans`, [G ZygorLevelingCommonDRAGON.lua:1629-1631]: `kill Meatgrinder
--    Sotok##186777` then `collect Qalashi Plans##193874`), and no loot table
--    hands 193874 out, so the item path reports it as a no-drop-source defect.
--    Not fixed here because its dropper, Meatgrinder Sotok (186777), has **no
--    spawn** in this DB (world.creature has no row for it) and neither has the
--    rest of the Waking Shores set (see the header of
--    2026_09_26_01_world_quest_relations.sql); a loot row for an unspawned
--    creature changes nothing. Same bucket as the `no_drop_source` work.
-- 3. 72267 / 72268 / 72269 (Ohn''s accept
--    marker has no creature within 200 yd of it ([L]) -- nothing to author a
--    relation from. 72269''s
--    zone-select step rather than an NPC interaction -- left to the user.
-- 1) Creature quest starters for the two quests with no source of any kind.
--    Both NPCs are QUESTGIVER-flagged ([L] creature_template.npcflag & 2),
--    spawned exactly on the client''s own `talk` step ([G]) -- and both have
--    **zero** rows in creature_queststarter for *any* quest, which is the
--    "one row lost" signature rather than an NPC that gives nothing.
-- 2) Quest 26296 "Evidence Collection": the giver is the NPC the client''s start.
--    Deliberately NOT touched: the `creature_loot_template` row that gives the
--    start item 58117 its QuestRequired = 1 (Moonbrook Thug 42677) -- with the
--    relation restored the bot accepts from Alpert and the bandanas are
--    ordinary quest drops, which is what that flag is for.
--    independent sources name it:
--      [G] ZygorLevelingAllianceCATA.lua:4165-4167
--            kill "Good-Boy" Bruce##43454
--            collect Weather-Beaten Coin##59143 |n
--            |tip You will automatically accept a quest upon looting this item.
--      [W] wowhead item=59143 / warcraft.wiki.gg/wiki/Weather-Beaten_Coin:
--            "The Weather-Beaten Coin drops from 'Good-Boy' Bruce in the Cape
--             of Stranglethorn."
--    Bruce (43454) is spawned at the guide''s first
--    step and the item is Unique and quest-bound; nothing here survives on a
--    drop-rate guess.

DELETE FROM `creature_loot_template` WHERE `Entry`=43454 AND `ItemType`=0 AND `Item`=59143;
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Comment`) VALUES
(43454, 0, 59143, 'Weather-Beaten Coin: An Old Sea Dog (26617) [G ZygorLevelingAllianceCATA.lua:4165-4167, W wowhead item=59143]');

DELETE FROM `creature_queststarter` WHERE `id` IN (1153, 1449);
DELETE FROM `creature_queststarter` WHERE `id`=42425 AND `quest`=26296;
INSERT INTO `creature_queststarter` (`id`, `quest`, `VerifiedBuild`) VALUES
(1153, 13661, 45745),
(1449, 26598, 45745),
(42425, 26296, 45745);
