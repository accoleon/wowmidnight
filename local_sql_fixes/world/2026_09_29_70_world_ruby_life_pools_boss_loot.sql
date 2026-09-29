-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_70_world_ruby_life_pools_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- ROADMAP ITEM 154 (d17/r14, 2026-09-29): "boss loot first, the other modern
-- dungeons' bosses next". This is Ruby Life Pools (map 2521), one of the ten
-- sampled maps that still have zero loot.
--
-- WHAT IS IN HERE, AND WHY ONLY THIS
--   * `world.creature_questitem` is the client's own per-creature QuestItem
--     list (Creature.db2, imported by TDB). `world.quest_objectives` (Type 1)
--     names the quest each item serves. The (boss, item) pairs below are the
--     client's own declaration - no item id here is invented.
--   * `creature_template_difficulty.LootID` is 0 for all three spawned bosses
--     (measured on the live world DB, 2026-09-29) and `creature_loot_template`
--     has no row for any of them, so the client's declarations were
--     unreachable: `Creature::GetLootId()` reads the current difficulty's
--     LootID, and 0 means no loot. Section 1 assigns LootID = Entry (the
--     convention `2026_09_27_14_world_azure_vault_boss_loot.sql` section 1
--     uses) on every difficulty row of the entry; section 2 adds the rows the
--     client declares.
--   * Row shape is this DB's own idiom for a QuestRequired row, not an
--     invention: Chance = 100, QuestRequired = 1, GroupId = 0, MinCount/
--     MaxCount = 1, LootMode = 1 - the tuple item 120's file measured across
--     the DB's QuestRequired = 1 rows and used for the same purpose
--     (`2026_09_27_04_world_creature_questitem_only_loot_rows.sql`).
--     QuestRequired = 1 gates the roll to a player who currently needs the item
--     (`LootStoreItem::Roll` -> `LootItem::AllowedForPlayer` ->
--     `Player::HasQuestForItem`), so no row can leak to anyone not on the
--     quest. None of the three authoring sources (reference-core SQL, the
--     `tdb/` dump, the client) carries a drop *rate*, so the DB's own idiom
--     stands in for it; no wowhead number is used here (that is the decision
--     the file's header leaves open).
--   * GEAR IS DELIBERATELY ABSENT. No source in the three carries this dungeon's
--     boss gear: the mines' loot SQL is all legacy content, `tdb/` carries no
--     `creature_loot_template` row for any of the entries, and the client has
--     no encounter-loot table at all (`JournalEncounter` names encounters, not
--     items; there is no `JournalEncounterItem`). The gear rows are a decision
--     (ROADMAP item 154), not authored here.
--   * NOT INCLUDED, on purpose:
--       - 194437 "Primal Ritual" (quest 66942 Enemy Engineering, x10): the
--         client declares it on this map's *trash* too (Deepstone Earthshaper
--         187969, Flashfrost Chillweaver 188067, Ashseer Flamelasher 190206,
--         Primalist Cinderweaver 190207/200380, Ruinous Stormbringer 195119,
--         Primalist Flamedancer 200379 - 9 carriers, only 2 of them bosses), so
--         it is a trash-loot row, not a boss one (the Azure Vault file's own
--         rule for 220737).
--       - 199822 (quest 70779 Tarjin's Tales): declared on this map's trash
--         (Flamegullet 197697, Thunderhead 197698) as well as on Kyrakka.
--       - 220737 "Storm Spirit": declared map-wide, a trash-loot decision.
--       - Erkhart Stormvein 190485 (the second half of the "Kyrakka and Erkhart
--         Stormvein" encounter, client DungeonEncounter 2623): no `creature`
--         spawn exists for him in this DB, so there is nothing to key a row to.
--         He is a decision row, not an authored row.
--
-- Identity of the bosses: the client's `DungeonEncounter` (MapID 2521) names
-- three encounters (Melidrussa Chillworn 2609, Kokia Blazehoof 2606, "Kyrakka
-- and Erkhart Stormvein" 2623); the spawned `creature` rows + name match give
-- the entries (188252, 189232, 199790). The guide's `bot_guide_step` kill
-- rows name the same three plus Erkhart. Confidence: high (client + spawns
-- agree).
-- ---------------------------------------------------------------------------

-- 1. Give the map's spawned bosses the loot id they already are (LootID = Entry,
--    the Azure Vault convention). Every difficulty row is written so the
--    client's fallback chain (Keystone 8 -> Mythic 23 -> Heroic 2 -> Normal 1;
--    Timewalking 24 -> Heroic 2) reads it on every difficulty this map can run.
UPDATE `creature_template_difficulty`
   SET `LootID` = `Entry`
 WHERE `Entry` IN (188252, 189232, 199790)
   AND `LootID` <> `Entry`;

-- 2. The client's quest-item declarations for those bosses (the Azure Vault
--    file's section 3 shape). `ItemType` 0 = item, `LootMode` 1 = all modes,
--    `GroupId` 0 = independent rows, <Chance> <QuestRequired> <LootMode>
--    <GroupId> <MinCount> <MaxCount>.

-- --- Melidrussa Chillworn (entry 188252) ---
-- --- Kokia Blazehoof (entry 189232) ---
-- --- Kyrakka (entry 199790) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((188252, 279573), (189232, 279573), (199790, 191782), (199790, 193397), (199790, 193412), (199790, 198480));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (188252, 0, 279573, 100, 1, 1, 0, 1, 1, 'Melidrussa Chillworn - Fading Voidwhisper x100 quest 98172 Trailing Xal''atath; creature_questitem 188252; Chance 100 = item 120 idiom'),
    (189232, 0, 279573, 100, 1, 1, 0, 1, 1, 'Kokia Blazehoof - Fading Voidwhisper x100 quest 98172 Trailing Xal''atath; creature_questitem 189232; Chance 100 = item 120 idiom'),
    (199790, 0, 191782, 100, 1, 1, 0, 1, 1, 'Kyrakka - Fresh Proto-Dragon Wings x10 quest 66364 To Fly a Kite; creature_questitem 199790; Chance 100 = item 120 idiom'),
    (199790, 0, 193397, 100, 1, 1, 0, 1, 1, 'Kyrakka - Kyrakka''s Fangs x1 quest 66862 Relic Recovery: Ruby Life Pools; creature_questitem 199790; Chance 100 = item 120 idiom'),
    (199790, 0, 193412, 100, 1, 1, 0, 1, 1, 'Kyrakka - Primal-Infused Dragon Egg x1 quest 66870 Preserving the Past: Ruby Life Pools; creature_questitem 199790; Chance 100 = item 120 idiom'),
    (199790, 0, 198480, 100, 1, 1, 0, 1, 1, 'Kyrakka - The Resplendent Pools x1 quest 70168 Sad Little Accidents; creature_questitem 199790; Chance 100 = item 120 idiom');
