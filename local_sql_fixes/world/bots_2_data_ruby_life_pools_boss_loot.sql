-- local_sql_fixes/world/2026_09_29_70_world_ruby_life_pools_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154: "boss loot first, the other modern
-- dungeons' bosses next". This is Ruby Life Pools (map 2521), one of the ten
-- sampled maps that still have zero loot.
-- Identity of the bosses: the client's `DungeonEncounter` (MapID 2521) names
-- three encounters (Melidrussa Chillworn 2609, Kokia Blazehoof 2606, "Kyrakka
-- and Erkhart Stormvein" 2623); the spawned `creature` rows + name match give
-- the entries (188252, 189232, 199790). The guide's `bot_guide_step` kill
-- rows name the same three plus Erkhart. Confidence: high (client + spawns
-- agree).
-- 1. Give the map's spawned bosses the loot id they already are (LootID = Entry,
-- the Azure Vault convention). Every difficulty row is written so the
-- client's fallback chain (Keystone 8 -> Mythic 23 -> Heroic 2 -> Normal 1;
-- Timewalking 24 -> Heroic 2) reads it on every difficulty this map can run.
-- 2. The client's quest-item declarations for those bosses (the Azure Vault
-- file's section 3 shape). `ItemType` 0 = item, `LootMode` 1 = all modes,
-- `GroupId` 0 = independent rows, <Chance> <QuestRequired> <LootMode>
-- <GroupId> <MinCount> <MaxCount>.
-- --- Melidrussa Chillworn (entry 188252) ---
-- --- Kokia Blazehoof (entry 189232) ---
-- --- Kyrakka (entry 199790) ---

DELETE FROM `creature_loot_template` WHERE `ItemType`=0 AND (`Entry`, `Item`) IN ((188252, 279573), (189232, 279573), (199790, 191782), (199790, 193397), (199790, 193412), (199790, 198480));
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `QuestRequired`, `Comment`) VALUES
(188252, 0, 279573, 1, 'Melidrussa Chillworn - Fading Voidwhisper x100 quest 98172 Trailing Xal\'atath; creature_questitem 188252; Chance 100 = item 120 idiom'),
(189232, 0, 279573, 1, 'Kokia Blazehoof - Fading Voidwhisper x100 quest 98172 Trailing Xal\'atath; creature_questitem 189232; Chance 100 = item 120 idiom'),
(199790, 0, 191782, 1, 'Kyrakka - Fresh Proto-Dragon Wings x10 quest 66364 To Fly a Kite; creature_questitem 199790; Chance 100 = item 120 idiom'),
(199790, 0, 193397, 1, 'Kyrakka - Kyrakka\'s Fangs x1 quest 66862 Relic Recovery: Ruby Life Pools; creature_questitem 199790; Chance 100 = item 120 idiom'),
(199790, 0, 193412, 1, 'Kyrakka - Primal-Infused Dragon Egg x1 quest 66870 Preserving the Past: Ruby Life Pools; creature_questitem 199790; Chance 100 = item 120 idiom'),
(199790, 0, 198480, 1, 'Kyrakka - The Resplendent Pools x1 quest 70168 Sad Little Accidents; creature_questitem 199790; Chance 100 = item 120 idiom');

DELETE FROM `creature_template_difficulty` WHERE `Entry` IN (188252, 189232, 199790);
INSERT INTO `creature_template_difficulty` (`Entry`, `DifficultyID`, `LevelScalingDeltaMin`, `LevelScalingDeltaMax`, `ContentTuningID`, `HealthScalingExpansion`, `HealthModifier`, `CreatureDifficultyID`, `TypeFlags`, `TypeFlags2`, `LootID`, `StaticFlags1`, `VerifiedBuild`) VALUES
(188252, 0, 2, 2, 2157, 0, 30, 214938, 2097256, 128, 188252, 536870912, 46658),
(188252, 1, 2, 2, 2548, 9, 35, 214938, 2097256, 128, 188252, 536870912, 47187),
(189232, 0, 0, 0, 0, 0, 32, 215918, 2097256, 67108992, 189232, 0, 0),
(189232, 1, 2, 2, 2548, 9, 30, 215918, 2097256, 67108992, 189232, 0, 47187),
(189232, 23, 2, 2, 1279, 9, 30, 215918, 2097256, 67108992, 189232, 0, 46658),
(199790, 0, 2, 2, 2157, 0, 20, 228285, 2097256, 0, 199790, 536870912, 46658),
(199790, 1, 2, 2, 2548, 9, 20, 228285, 2097256, 0, 199790, 536870912, 47187);
