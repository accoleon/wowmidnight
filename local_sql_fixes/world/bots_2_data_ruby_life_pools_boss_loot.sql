-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_70_world_ruby_life_pools_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154 (d17/r14, 2026-09-29): "boss loot first, the other modern
-- dungeons''s own per-creature QuestItem
--     list (Creature.db2, imported by TDB). `world.quest_objectives` (Type 1)
--     names the quest each item serves. The (boss, item) pairs below are the
--     client''s declarations were
--     unreachable: `Creature::GetLootId()` reads the current difficulty''s own idiom for a QuestRequired row, not an
--     invention: Chance = 100, QuestRequired = 1, GroupId = 0, MinCount/
--     MaxCount = 1, LootMode = 1 - the tuple item 120''s QuestRequired = 1 rows and used for the same purpose
--     (`2026_09_27_04_world_creature_questitem_only_loot_rows.sql`).
--     QuestRequired = 1 gates the roll to a player who currently needs the item
--     (`LootStoreItem::Roll` -> `LootItem::AllowedForPlayer` ->
--     `Player::HasQuestForItem`), so no row can leak to anyone not on the
--     quest. None of the three authoring sources (reference-core SQL, the
--     `tdb/` dump, the client) carries a drop *rate*, so the DB''s header leaves open).
--   * GEAR IS DELIBERATELY ABSENT. No source in the three carries this dungeon'' loot SQL is all legacy content, `tdb/` carries no
--     `creature_loot_template` row for any of the entries, and the client has
--     no encounter-loot table at all (`JournalEncounter` names encounters, not
--     items; there is no `JournalEncounterItem`). The gear rows are a decision
--     (ROADMAP item 154), not authored here.
--   * NOT INCLUDED, on purpose:
--       - 194437 "Primal Ritual" (quest 66942 Enemy Engineering, x10): the
--         client declares it on this map''s own
--         rule for 220737).
--       - 199822 (quest 70779 Tarjin's Tales): declared on this map's trash
--         (Flamegullet 197697, Thunderhead 197698) as well as on Kyrakka.
--       - 220737 "Storm Spirit": declared map-wide, a trash-loot decision.
--       - Erkhart Stormvein 190485 (the second half of the "Kyrakka and Erkhart
--         Stormvein" encounter, client DungeonEncounter 2623): no `creature`
--         spawn exists for him in this DB, so there is nothing to key a row to.
--         He is a decision row, not an authored row.
-- Identity of the bosses: the client''s `bot_guide_step` kill
-- rows name the same three plus Erkhart. Confidence: high (client + spawns
-- agree).
-- 1. Give the map''s fallback chain (Keystone 8 -> Mythic 23 -> Heroic 2 -> Normal 1;
--    Timewalking 24 -> Heroic 2) reads it on every difficulty this map can run.
-- 2. The client''s section 3 shape). `ItemType` 0 = item, `LootMode` 1 = all modes,
--    `GroupId` 0 = independent rows, <Chance> <QuestRequired> <LootMode>
--    <GroupId> <MinCount> <MaxCount>.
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
