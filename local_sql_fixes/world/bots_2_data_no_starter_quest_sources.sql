-- What this file fixes (all four are the "no source of any kind" shape):
-- a) quest 25377 "The Horde's Hoard" (Vashj'ir, 3 rows) - started by the item
-- `Tattered Treasure Map##53053` ([C] ItemSparse.StartQuestID), which has
-- **no loot row anywhere** ([L] creature_loot_template / gameobject_loot_template
-- / reference_loot_template all empty for 53053). The guide's own accept
-- step kills the dropper:
-- [G] ZygorLevelingAllianceCATA.lua:37113-37115
-- kill Clacksnap Pincer##39918+
-- accept The Horde's Hoard##25377 |goto Kelp'thar Forest/0 48.83,39.18
-- |tip You will eventually automatically accept this quest after looting.
-- [W] wowhead item=53053 / warcraft.wiki.gg/wiki/Tattered_Treasure_Map:
-- "It is looted from Clacksnap Pincer." ... "The Tattered Treasure Map
-- drops from Clacksnap Pincers in Kelp'thar Forest."
-- 39918 has 16 default-phase spawns on map 0 around (-4672, 3714) ([L]
-- world.creature), i.e. the guide's own camp.
-- b) quest 25736 "The Floodsurge Core" (Wetlands, 1 row) - started by the item
-- `Floodsurge Core##55243` ([C]), and its one and only loot row is gated on
-- the quest it starts:
-- [L] creature_loot_template (41167, 55243) Chance 100 QuestRequired 1
-- so it can never drop before the quest is taken (the chicken-and-egg the
-- ledger's DescribeItemQuestSource names). The dropper is the creature the
-- guide's step kills, and the item's own "provided" text agrees:
-- [G] ZygorLevelingAllianceCATA.lua:2616-2618
-- kill Torrention##41167
-- collect Floodsurge Core##55243 |n
-- |tip You will automatically accept a quest upon looting this item.
-- [W] wowhead item=55243 / wowpedia The_Floodsurge_Core: "looted from
-- Torrention", "This is all that's left of the huge elemental that
-- attacked you".
-- 41167 has two default-phase spawns on map 0 at (-3954,-2358) ([L]).
-- QuestRequired 1 -> 0 is the whole fix: the quest is auto-accepted on loot
-- (`Flags` has QUEST_FLAGS_AUTO_ACCEPT), so no relation is authored.
-- c) quests 40823 / 40824 / 42128 / 44089 (the Legion **Warlock order-hall**
-- chain of the Warlock Intro & Artifacts guide, 5 rows) - no
-- creature_queststarter row, no gameobject_queststarter row and no item
-- StartQuestID ([C] `wowdb2 quest <id>` prints "none"), so DoAccept never
-- finds a giver and writes the row from its last branch. Their givers are
-- the order-hall stewards **Calydus (101097)** and **Ritssyn Flamescowl
-- (101921)**, both present in `creature_template` with their ender
-- relations but with no `creature_queststarter` row for *any* quest and no
-- spawn at all:
-- [L] creature_template 101097 Calydus npcflag 3, ends 40684/40712/40729/
-- 40731/40821/41156/41750/42125/43254/43984/44089/44099;
-- 101921 Ritssyn Flamescowl npcflag 16777216, ends 40823/40824/41748
-- [L] creature: SELECT COUNT(*) FROM creature WHERE id IN (101097,101921)
-- -> 0; map 1107 (Dreadscar Rift) has 0 creature and 0 gameobject rows
-- [G] the compiled accept steps name them:
-- 40823 accept, step_order 51: `talk Calydus##101097` +
-- `accept Rebuilding the Council##40823 |goto Dreadscar Rift/0 37.64,31.19`
-- 40824 accept, step_order 53: `talk Ritssyn Flamescowl##101921` +
-- `accept The Path of the Dreadscar##40824 |goto Dreadscar Rift/0 30.91,58.21`
-- 42128 accept, step_order 59: `talk Calydus##101097` +
-- `accept Ritual Reagents##42128 |goto Dreadscar Rift/0 37.65,31.23`
-- 44089 accept, step_order 80: `talk Calydus##101097` +
-- `accept A Greater Arsenal##44089 |goto Dreadscar Rift/0 37.65,31.23`
-- [L] the client's own accept markers ([L] quest_poi, BlobIndex 0 Index 0,
-- ObjectiveIndex -1) sit on those same points:
-- 42128 (-840, 4426, 742) - Dalaran, a different quest
-- 44089 (3121, 1106, 286) == the guide's Calydus point, both
-- "Ritual Reagents" and "A Greater Arsenal" are accepted from him
-- 40823 (-831, 4584) / 40824 (3037, 894) are the *objective* blobs;
-- 40823's -1 blob (2984, 1158, 248) is Ritssyn's own spot and is the
-- guide's `turnin 40823 |goto Dreadscar Rift/0 30.91,58.21`, which the
-- same step then uses to `accept 40824`
-- So: Calydus stands at map 1107 (3121,1106,286) and Ritssyn at
-- map 1107 (2984,1157,248); the accept markers and the guide agree to 1 yd.
-- 42128's ender is Calydus' Dalaran copy **106610** (npcflag 2): same gap,
-- same one-row loss, spawned here too so the accept this file enables is not

DELETE FROM `creature` WHERE `guid` IN (397135, 397141, 397142);
INSERT INTO `creature` (`guid`, `id`, `map`, `equipment_id`, `position_x`, `position_y`, `position_z`, `orientation`) VALUES
(397135, 101097, 1107, 1, 3121, 1106, 286, 2.77507),
(397141, 101921, 1107, 1, 2984, 1157, 212, 2.77507),
(397142, 106610, 1220, 1, -840, 4426, 742, 2.77507);

DELETE FROM `creature_loot_template` WHERE `Entry`=41167;
DELETE FROM `creature_loot_template` WHERE `Entry`=39918 AND `ItemType`=0 AND `Item`=53053;
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Comment`) VALUES
(39918, 0, 53053, 'Tattered Treasure Map: The Horde\'s Hoard (25377) [G ZygorLevelingAllianceCATA.lua:37113-37115, W wowhead item=53053]'),
(41167, 0, 55243, 'Floodsurge Core: The Floodsurge Core (25736) [G ZygorLevelingAllianceCATA.lua:2616-2618, W wowhead item=55243]');

DELETE FROM `creature_queststarter` WHERE `id`=101921;
DELETE FROM `creature_queststarter` WHERE `id`=101097 AND `quest` IN (40823, 42128, 44089);
INSERT INTO `creature_queststarter` (`id`, `quest`, `VerifiedBuild`) VALUES
(101097, 40823, 69497),
(101097, 42128, 69497),
(101097, 44089, 69497),
(101921, 40824, 69497);
