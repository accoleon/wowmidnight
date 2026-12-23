-- The `no_starter` triage rows that are still open after the gameobject-starter
-- work: the quests whose *relation* is missing.
-- 25 `no_starter` rows were open. They split by what their `detail` says and by
-- whose gap it is; this file carries only the ones that are the world data's:
-- 13661 Heartfelt Appreciation creature_queststarter -- no source of any kind
-- 26598 The Heart of Mokk creature_queststarter -- no source of any kind
-- 26296 Evidence Collection creature_queststarter -- the accept marker is
-- on the NPC, but TDB has no starter row
-- 26617 An Old Sea Dog creature_loot_template -- the start item's
-- dropper has no loot row at all
-- Evidence tags, as in 2026_09_26_01_world_quest_relations.sql:
-- [G] the Zygor guide the bots compile their route from, quoted with file line
-- (client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/...):
-- the `talk <NPC>##<entry>` / `kill <NPC>##<entry>` step the accept line
-- belongs to is what names the NPC;
-- [C] the client's own data, read with dev-tools/wowdb2 (`quest <id>` prints
-- the ItemSparse.StartQuestID / SPELL_EFFECT_QUEST_START rows, `item <id>`
-- the name);
-- [W] wowhead / warcraft.wiki.gg (the item's "drops from", the quest's
-- "Starts at");
-- [L] this world DB: `creature_questender` (who *turns the quest in*),
-- `quest_poi`/`quest_poi_points` (the client's accept marker, Idx1 = 0,
-- ObjectiveIndex = -1), `creature`/`creature_template` (the spawn and its
-- NPC flags), and `characters.bot_problematic_quests` (the triage row,
-- with the compiled route index it was recorded at).
-- All statements are idempotent (each DELETE removes exactly what the INSERT
-- below adds).
-- WHAT IS *NOT* HERE, DELIBERATELY
-- 2. 65995 The Obsidian Citadel -- item-started too ([C]: item 193874 `Qalashi
-- Plans`, [G ZygorLevelingCommonDRAGON.lua:1629-1631]: `kill Meatgrinder
-- Sotok##186777` then `collect Qalashi Plans##193874`), and no loot table
-- hands 193874 out, so the item path reports it as a no-drop-source defect.
-- Not fixed here because its dropper, Meatgrinder Sotok (186777), has **no
-- spawn** in this DB (world.creature has no row for it) and neither has the
-- rest of the Waking Shores set (see the header of
-- 2026_09_26_01_world_quest_relations.sql); a loot row for an unspawned
-- creature changes nothing. Same bucket as the `no_drop_source` work.
-- 3. 72267 / 72268 / 72269 (Ohn'ahran Plains / Azure Span / Thaldraszus) --
-- no `ItemSparse.StartQuestID` and no `SPELL_EFFECT_QUEST_START` row ([C]),
-- no creature/gameobject starter or ender ([L]), and 72267/72268's accept
-- marker has no creature within 200 yd of it ([L]) -- nothing to author a
-- relation from. 72269's marker does sit 1.4 yd from a QUESTGIVER-flagged
-- NPC, Unatos (193015), but he starts only 72406 and ends nothing, and the
-- guide accepts all three at one shared point (`The Waking Shores/0
-- 76.52,34.23`, 3 000+ yd from Unatos), which reads as the campaign's
-- zone-select step rather than an NPC interaction -- left to the user.
-- 1) Creature quest starters for the two quests with no source of any kind.
-- Both NPCs are QUESTGIVER-flagged ([L] creature_template.npcflag & 2),
-- spawned exactly on the client's accept marker ([L] quest_poi; 0.5 and

DELETE FROM `creature_loot_template` WHERE `Entry`=43454 AND `ItemType`=0 AND `Item`=59143;
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Comment`) VALUES
(43454, 0, 59143, 'Weather-Beaten Coin: An Old Sea Dog (26617) [G ZygorLevelingAllianceCATA.lua:4165-4167, W wowhead item=59143]');

DELETE FROM `creature_queststarter` WHERE `id` IN (1153, 1449);
DELETE FROM `creature_queststarter` WHERE `id`=42425 AND `quest`=26296;
INSERT INTO `creature_queststarter` (`id`, `quest`, `VerifiedBuild`) VALUES
(1153, 13661, 45745),
(1449, 26598, 45745),
(42425, 26296, 45745);
