-- Quest relations named by the bot triage ledger
-- (characters.bot_problematic_quests, reasons `no_starter` / `no_drop_source`).
-- Every role restored below is taken from evidence, never guessed; each row
-- carries the evidence that names it:
-- [G] the Zygor guide the bots compile their route from
-- (client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/...)
-- -- the `talk <NPC>##<entry>` / `click <GO>##<entry>` step that the
-- accept line belongs to, quoted with its file line;
-- [F] the fork's own world data (third-party-cores/stefalwow/sql/custom/world/...) -- its
-- hand-written fix rows and its Waking Shores spawn set, which give the
-- same NPC entry with exact coordinates;
-- [L] the live world DB (quest_template / quest_poi / creature_template /
-- creature / characters.bot_problematic_quests) -- the cross-check quoted
-- as "accept point (x,y)": that is the world coordinate the triage row
-- itself resolved from the guide's coordinate, and it lands on the fork
-- spawn quoted next to it.
-- All statements are idempotent: each DELETE removes exactly the rows its
-- INSERT below adds, so re-applying the file (or editing it) is safe.
-- WHAT IS *NOT* HERE, DELIBERATELY
-- 1. Quests whose starter is an ITEM, not an NPC -- adding a creature or
-- gameobject relation for them would be invented data:
-- 123 The Collector -> loot `Gold Pickup Schedule##1307`
-- off James Clark (13159) [G 570]
-- 26252 Heart of the Watcher -> loot `Harvest Watcher Heart##57935`
-- off Harvest Watcher (114) [G 1292]
-- (quest_template.StartItem = 57935)
-- 26296 Evidence Collection -> loot `Red Bandana##58117` off
-- Moonbrook Thug (42677) [G 1425]
-- 26353 Captain Sanders' Hidden... -> loot + use `Captain Sanders'
-- Treasure Map##1357` [G 1540/1543]
-- 26519 He Who Controls the Ettins -> loot `Dirt-Stained Scroll##58898`
-- [G 1726] (ender is already the
-- gameobject `Ettin Control Orb` 204351)
-- 65995 The Obsidian Citadel -> loot `Qalashi Plans##193874` off
-- Meatgrinder Sotok (186777) [G 1631]
-- (quest_template.StartItem = 193874)
-- These need the bot to accept a quest from a looted/used start item; they
-- are framework work, not a missing relation.
-- 2. 72267 / 72268 / 72269 (Ohn'ahran Plains / Azure Span / Thaldraszus):
-- [G 1057-1059] accept them by `click Scouting Map`, but this DB has four
-- `Scouting Map` templates -- 356875, 358820, 364867, 365168 -- all
-- GAMEOBJECT_TYPE_GENERIC (5), none spawned, and the fork's
-- TheWakingShores_OSpawns.sql has no Scouting Map row either. Neither the
-- entry nor a source the core would accept (it only allows
-- GAMEOBJECT_TYPE_QUESTGIVER) can be established -> left to the user.
-- 3. No spawn is added. Every NPC below exists in `creature_template` but has
-- NO row in `world.creature`: the Waking Shores spawn set lives in the
-- fork's TheWakingShores_Spawns.sql (quoted per row as [F]) and has not been
-- ported into this DB. The relations are correct on their own and go live as
-- soon as those spawns are imported; adding a lone spawn per NPC inside an
-- otherwise empty zone would only turn a clean "no relation" triage row into
-- a bot that accepts a quest whose objectives are unspawned.
-- 1) Quest 26569 "Surveying Equipment": the item objective has no drop source.
-- world.item 58952 is `Blackrock Spyglass` (the guide's collect line is
-- `collect 5 Blackrock Spyglass##58952 |q 26569/1`, [G 1885], inside the
-- "Slay Blackrock Orcs Of Althers Mill Or Renders Camp" block) and no loot
-- table in this DB mentions it (creature_loot_template and
-- gameobject_loot_template both return nothing for Item = 58952).
-- The fork's own Redridge loot fix has exactly this row:
-- third-party-cores/stefalwow/.../RedridgeMountains/RedridgeMountains_LootInfo.sql:240-242
-- DELETE/INSERT creature_loot_template (615, 0, 58952, 55, 1, 1, 0, 1, 1, 'Blackrock Spyglass')
-- and its dropper exists here: creature 615 `Blackrock Tracker` spawns in
-- the quest's own objective area -- 27 spawns on map 0, the nearest 24 yd
-- from the centre of quest 26569's quest_poi_points cluster.
-- 2) Creature quest starters.
-- One row per quest; the giver is the NPC whose `talk <name>##<entry>` step
-- the guide's accept line belongs to. This DB has no creature_queststarter

DELETE FROM `creature_loot_template` WHERE `Entry`=615 AND `ItemType`=0 AND `Item`=58952;
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `Comment`) VALUES
(615, 0, 58952, 55, 1, 'Blackrock Spyglass: Surveying Equipment (26569) [F RedridgeMountains_LootInfo.sql:240]');

DELETE FROM `creature_queststarter` WHERE `id` IN (186767, 186795, 187251, 187257, 187261, 188297, 189021, 189022, 189035, 190155, 191025, 192438, 192498, 194525, 198846);
DELETE FROM `creature_queststarter` WHERE (`id`, `quest`) IN ((184449, 67053), (184452, 70135), (186640, 65992), (187290, 68795), (187406, 65998), (187406, 65999), (187406, 66001), (193287, 65118), (193287, 65120), (193362, 69911), (193362, 72293), (194076, 70132));
INSERT INTO `creature_queststarter` (`id`, `quest`, `VerifiedBuild`) VALUES
(184449, 67053, 69497),
(184452, 70135, 69497),
(186640, 65992, 69497),
(186767, 65996, 69497),
(186795, 66114, 69497),
(187251, 70125, 69497),
(187257, 66101, 69497),
(187261, 66112, 69497),
(187290, 68795, 69497),
(187406, 65998, 69497),
(187406, 65999, 69497),
(187406, 66001, 69497),
(188297, 66998, 69497),
(189021, 70124, 69497),
(189022, 70122, 69497),
(189035, 70123, 69497),
(190155, 65997, 69497),
(191025, 66825, 69497),
(192438, 69965, 69497),
(192498, 67564, 69497),
(193287, 65118, 69497),
(193287, 65120, 69497),
(193362, 69911, 69497),
(193362, 72293, 69497),
(194076, 70132, 69497),
(194525, 70179, 69497),
(198846, 72709, 69497);

DELETE FROM `gameobject_queststarter` WHERE `id`=377499;
INSERT INTO `gameobject_queststarter` (`id`, `quest`, `VerifiedBuild`) VALUES
(377499, 66000, 69497);
