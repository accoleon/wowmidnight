-- ---------------------------------------------------------------------------
-- The live `no_starter` bucket after the item-105 closure (8 rows / 5 quests,
-- triaged 2026-09-28 in slice `nostarter2`). Each row is proved below from
-- [L] this world DB, [G] the Zygor guide the bots compile their route from
-- (client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/...),
-- [C] the client''s Hoard" (Vashj''s own accept
--     step kills the dropper:
--       [G] ZygorLevelingAllianceCATA.lua:37113-37115
--             kill Clacksnap Pincer##39918+
--             accept The Horde's Hoard##25377 |goto Kelp'thar Forest/0 48.83,39.18
--             |tip You will eventually automatically accept this quest after looting.
--       [W] wowhead item=53053 / warcraft.wiki.gg/wiki/Tattered_Treasure_Map:
--             "It is looted from Clacksnap Pincer." ... "The Tattered Treasure Map
--              drops from Clacksnap Pincers in Kelp''s own camp.
--  b) quest 25736 "The Floodsurge Core" (Wetlands, 1 row) - started by the item
--     `Floodsurge Core##55243` ([C]), and its one and only loot row is gated on
--     the quest it starts:
--       [L] creature_loot_template (41167, 55243) Chance 100 QuestRequired 1
--     so it can never drop before the quest is taken (the chicken-and-egg the
--     ledger''s step kills, and the item''s left of the huge elemental that
--             attacked you".
--     41167 has two default-phase spawns on map 0 at (-3954,-2358) ([L]).
--     QuestRequired 1 -> 0 is the whole fix: the quest is auto-accepted on loot
--     (`Flags` has QUEST_FLAGS_AUTO_ACCEPT), so no relation is authored.
--  c) quests 40823 / 40824 / 42128 / 44089 (the Legion **Warlock order-hall**
--     chain of the Warlock Intro & Artifacts guide, 5 rows) - no
--     creature_queststarter row, no gameobject_queststarter row and no item
--     StartQuestID ([C] `wowdb2 quest <id>` prints "none"), so DoAccept never
--     finds a giver and writes the row from its last branch. Their givers are
--     the order-hall stewards **Calydus (101097)** and **Ritssyn Flamescowl
--     (101921)**, both present in `creature_template` with their ender
--     relations but with no `creature_queststarter` row for *any* quest and no
--     spawn at all:
--       [L] creature_template 101097 Calydus npcflag 3, ends 40684/40712/40729/
--           40731/40821/41156/41750/42125/43254/43984/44089/44099;
--           101921 Ritssyn Flamescowl npcflag 16777216, ends 40823/40824/41748
--       [L] creature: SELECT COUNT(*) FROM creature WHERE id IN (101097,101921)
--           -> 0; map 1107 (Dreadscar Rift) has 0 creature and 0 gameobject rows
--       [G] the compiled accept steps name them:
--           40823 accept, step_order 51: `talk Calydus##101097` +
--                 `accept Rebuilding the Council##40823 |goto Dreadscar Rift/0 37.64,31.19`
--           40824 accept, step_order 53: `talk Ritssyn Flamescowl##101921` +
--                 `accept The Path of the Dreadscar##40824 |goto Dreadscar Rift/0 30.91,58.21`
--           42128 accept, step_order 59: `talk Calydus##101097` +
--                 `accept Ritual Reagents##42128 |goto Dreadscar Rift/0 37.65,31.23`
--           44089 accept, step_order 80: `talk Calydus##101097` +
--                 `accept A Greater Arsenal##44089 |goto Dreadscar Rift/0 37.65,31.23`
--       [L] the client''s Calydus point, both
--                 "Ritual Reagents" and "A Greater Arsenal" are accepted from him
--           40823 (-831, 4584) / 40824 (3037, 894) are the *objective* blobs;
--           40823's -1 blob (2984, 1158, 248) is Ritssyn's own spot and is the
--           guide''s ender is Calydus''s template carries only UNIT_NPC_FLAG_SPELLCLICK (he is the
--     `clicknpc` target of 40823's resurrect objective); the core's accept path
--     requires UNIT_NPC_FLAG_QUESTGIVER (`Player::CanInteractWithQuestGiver` ->
--     `GetNPCIfCanInteractWith(..., UNIT_NPC_FLAG_QUESTGIVER)`), so the flag is
--     added and the spell-click flag kept. Calydus (3) and 106610 (2) already
--     carry it.
-- Deliberately NOT here:
--   * quest **40716 "The Sixth"** (1 row, same bucket): its giver is
--     `Ritssyn Flamescowl##103506`, which the guide itself marks as a scripted
--     summon - [G] ZygorLevelingCommonLEGION.lua:25520-25522
--     `talk Ritssyn Flamescowl##103506 |tip Appears next to you.` - and its
--     client accept marker (-842,4447,696) sits at a z 696 that is ~45 yd below
--     every Legion-Dalaran spawn within 20 yd of it (742.62 at -843,4431;
--     737.61 at -834,4399; 740.24 at -791,4386 - [L] world.creature map 1220),
--     i.e. the marker is an approximate point inside the city, not a standing
--     spot. There is no script in this DB that summons 103506 and its ender
--     101456 has no spawn either, so a static spawn would author a permanent
--     duplicate of a scenario NPC at a guessed floor. The row is closed in the
--     ledger as a scenario-content gap instead - see
--     dev-tools/quest-ledger/no_starter-closure.sql.
--   * the rest of the order-hall content: map 1107 is entirely unspawned, so the
--     *objectives* of 40823/40824/42128/44089 (the Dreadscar scenario, the
--     Dalaran reagent pickups, the artifact player-choice) remain undoable. That
--     is a different work item (objective_unreachable / objective_no_credit),
--     not the starter this file restores.
-- Idempotent: every DELETE removes exactly the rows the INSERT below adds, and
-- the npcflag UPDATE is written as an absolute value, not as an OR.
-- ===========================================================================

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
