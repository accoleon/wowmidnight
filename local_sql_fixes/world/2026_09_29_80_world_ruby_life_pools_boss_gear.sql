-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_80_world_ruby_life_pools_boss_gear.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- ROADMAP ITEM 154 (d17/r14 + the user's 2026-09-29 decisions l1/l3/l5):
-- "boss loot first, the other modern dungeons' bosses next". The file
-- `2026_09_29_70_world_ruby_life_pools_boss_loot.sql` gave this map's spawned bosses `LootID = Entry` and the
-- client-declared *quest* items; every one of them still had ZERO gear, so a
-- boss kill here could yield nothing but a quest item. This file authors the
-- gear, from wowhead's per-NPC encounter journal - the method the user approved
-- (`l1`), with the audited spawned-but-undeclared bosses folded in (`l3`).
--
-- THE SOURCE OF EVERY NUMBER IN THIS FILE
--   * The per-NPC encounter-journal page, Normal difficulty:
--       https://www.wowhead.com/npc=<entry>/normal-encounter-journal
--     Wowhead server-renders the page's `drops` listview into the HTML
--     (`new Listview({template: 'item', id: 'drops', ...})`), so every item
--     carries its observed count and denominator *per difficulty*: mode 1 =
--     Normal (the one used here), 2 = Heroic, 23 = Mythic, 8 = Mythic Keystone,
--     24 = Timewalking, 0 = all difficulties pooled, -2 = no observation.
--   * `Chance` is a PERCENT in this schema; the calibration is
--     `2026_09_27_14_world_azure_vault_boss_loot.sql`, whose row for item 193633
--     reads wowhead's Normal `1108/5249` as 21.11. Every row below is therefore
--     `Chance = count / outof * 100` rounded to 2 decimals, and its Comment
--     carries the raw `count/outof` plus the difficulty, so a reviewer can
--     re-derive it from the URL above.
--   * These are wowhead's *observed* client-side rates, not a Blizzard file.
--   * WHY NORMAL AND NOT POOLED OR HEROIC: on wowhead a dungeon's later bosses'
--     pages list the *whole dungeon's* item pool, but only the boss's own items
--     carry that boss's Normal count. Measured across all nine maps of this
--     pass: **no item id carries a positive Normal count on two bosses of the
--     same dungeon** (Normal partitions cleanly; Heroic and Mythic repeat
--     counts across pages). Normal is thus the only difficulty whose counts
--     identify the owner - and the one the Azure Vault file used.
--   * Every item id was resolved against the client by name
--     (`dev-tools/wowdb2 item <id>`, ItemSparse.Display): all 20 ids exist and their names
--     agree with wowhead's. No item id in this file is invented.
--
-- ROW SHAPE (the Azure Vault file's section 2, this DB's own idiom)
--   `ItemType` 0 = item, `QuestRequired` 0 = gear, `LootMode` 1 = every mode,
--   `GroupId` 0 = each row rolls on its own kill, `MinCount`/`MaxCount` 1.
--   GroupId 0 matches the shape of wowhead's independent per-item counts (its
--   rates do not sum to one drop per kill), so a kill can legitimately yield no
--   gear; the per-boss sums are in each section comment.
--
-- A KILL'S PATH (unchanged by this file): `Creature::GetLootId()` reads the
-- current difficulty's `creature_template_difficulty.LootID`, which
-- `2026_09_29_70_world_ruby_life_pools_boss_loot.sql` sets to `Entry` on every difficulty row (0/1/2/23), so
-- the client's fallback chain (Keystone 8 -> Mythic 23 -> Heroic 2 -> Normal 1;
-- Timewalking 24 -> Heroic 2) reaches it. Only the Azure Vault's four bosses
-- are registered encounters in this tree (`instance_azure_vault.cpp`); these
-- bosses are unported content (item 138), so a kill takes the ordinary
-- `Loot::FillLoot` path - one roll per row per kill, the item to one eligible
-- looter. Either way the Chance is the per-kill chance the party sees.
--
-- DELIBERATELY NOT IN THIS FILE
--   * The quest-item rows - already authored by `2026_09_29_70_world_ruby_life_pools_boss_loot.sql`.
--   * Trash loot and the zone-wide / map-wide pools (the 7x file's header lists
--     those decisions; `Storm Spirit` 220737 is the Azure Vault's).
--   * The junk / currency / quest-starter rows every one of these pages also
--     lists (quality 0 greys, `Timewarped Badge`, `Dragon Isles Supplies`,
--     `Story of a ... Victory`), and the quality-2 pre-season pieces some pages
--     carry with a Mythic-only count. Gear only: quality 3, class 2 (weapon) or
--     4 (armor) - the set the Azure Vault file authored.
--   * The items a page lists whose observed rate belongs to another boss of the
--     same dungeon (see the Normal-partition note):
--   * Kyrakka (199790) is one half of the client's encounter 2623 ("Kyrakka and Erkhart
--     Stormvein"); Erkhart 190485 has no spawn in this DB (the 70 file's decision row),
--     and wowhead attributes the encounter's observed drops to Erkhart's page - its
--     Normal counts are the exact nine items Kyrakka's own page lists (verified id for
--     id), so Kyrakka's rows cite `npc=190485` and are the encounter's own rates.
--   * Erkhart Stormvein 190485: no `creature` spawn, so no row is keyed to him (70 file).
--
-- SOURCE PAGES USED IN THIS FILE
--     https://www.wowhead.com/npc=188252/normal-encounter-journal  (Melidrussa Chillworn)
--     https://www.wowhead.com/npc=189232/normal-encounter-journal  (Kokia Blazehoof)
--     https://www.wowhead.com/npc=190485/normal-encounter-journal  (Erkhart Stormvein - the page the encounter-2623 rates come from)
--
-- ITEM LEVEL (roadmap item 155 - stated so the next reader is not misled):
-- drops arrive at the *template's* item level, not the receiver's (`Loot.cpp`
-- calls the static `Item::GetItemLevel(...)` with no `Player*` on this path).
-- This file changes no item id to fake that; the fix is item 155's.
--
-- IDEMPOTENT: the LootID UPDATE is guarded on `LootID <> Entry`, so it is a
-- no-op once the rows carry the id; the 7x file carries the same UPDATE and
-- neither is applied on the live DB at the time of writing; the loot rows are DELETEd by `(ItemType, Entry, Item)` and
-- re-INSERTed, the shape `2026_09_27_04_...sql` uses.
--
-- NOTHING HERE IS APPLIED BY ITS AUTHOR. The boot updater applies it; a
-- reviewer should dry-run it first, e.g.:
--   START TRANSACTION;
--   source local_sql_fixes/world/2026_09_29_80_world_ruby_life_pools_boss_gear.sql
--   SELECT Entry, DifficultyID, LootID FROM creature_template_difficulty
--    WHERE Entry IN (188252, 189232, 199790);          -- every row = Entry
--   SELECT Entry, COUNT(*) FROM creature_loot_template
--    WHERE ItemType = 0 AND Entry IN (188252, 189232, 199790) GROUP BY Entry;  -- 188252: 5, 189232: 6, 199790: 9
--   ROLLBACK;
-- ---------------------------------------------------------------------------

-- 1. Give the map's spawned bosses the loot id they are (the same guarded
--    UPDATE `2026_09_29_70_world_ruby_life_pools_boss_loot.sql` carries; on the live DB LootID is still 0 for these entries).
UPDATE `creature_template_difficulty`
   SET `LootID` = `Entry`
 WHERE `Entry` IN (188252, 189232, 199790)
   AND `LootID` <> `Entry`;

-- 2. The gear tables. `ItemType` 0 = item, `Chance` = percent (see the header),
--    `QuestRequired` 0, `LootMode` 1, `GroupId` 0 = independent rows, 1/1.

-- --- Melidrussa Chillworn (entry 188252, 5 items, 3679/5986 observed drops = 61.5%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((188252, 193728),(188252, 193757),(188252, 193758),(188252, 193759),(188252, 193761));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (188252, 0, 193728, 8.12, 0, 1, 0, 1, 1, 'Melidrussa Chillworn - Scaleguard''s Stalwart Greatboots (Feet); wowhead npc=188252 Normal 486/5986 = 8.12%'),
    (188252, 0, 193757, 26.71, 0, 1, 0, 1, 1, 'Melidrussa Chillworn - Ruby Whelp Shell (Trinket); wowhead npc=188252 Normal 1599/5986 = 26.71%'),
    (188252, 0, 193758, 7.68, 0, 1, 0, 1, 1, 'Melidrussa Chillworn - Subjugator''s Chilling Grips (Hands); wowhead npc=188252 Normal 460/5986 = 7.68%'),
    (188252, 0, 193759, 6.82, 0, 1, 0, 1, 1, 'Melidrussa Chillworn - Egg Tender''s Leggings (Legs); wowhead npc=188252 Normal 408/5986 = 6.82%'),
    (188252, 0, 193761, 12.13, 0, 1, 0, 1, 1, 'Melidrussa Chillworn - Chillworn''s Infusion Staff (Two-Hand); wowhead npc=188252 Normal 726/5986 = 12.13%');
-- --- Kokia Blazehoof (entry 189232, 6 items, 3548/5743 observed drops = 61.8%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((189232, 193762),(189232, 193763),(189232, 193764),(189232, 193765),(189232, 193766),(189232, 193767));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (189232, 0, 193762, 7.63, 0, 1, 0, 1, 1, 'Kokia Blazehoof - Blazebinder''s Hoof (Trinket); wowhead npc=189232 Normal 438/5743 = 7.63%'),
    (189232, 0, 193763, 28.42, 0, 1, 0, 1, 1, 'Kokia Blazehoof - Fireproof Drape (Back); wowhead npc=189232 Normal 1632/5743 = 28.42%'),
    (189232, 0, 193764, 6.62, 0, 1, 0, 1, 1, 'Kokia Blazehoof - Invader''s Firestorm Chestguard (Chest); wowhead npc=189232 Normal 380/5743 = 6.62%'),
    (189232, 0, 193765, 6.83, 0, 1, 0, 1, 1, 'Kokia Blazehoof - Blazebound Lieutenant''s Helm (Head); wowhead npc=189232 Normal 392/5743 = 6.83%'),
    (189232, 0, 193766, 11.04, 0, 1, 0, 1, 1, 'Kokia Blazehoof - Kokia''s Burnout Rod (Off-Hand); wowhead npc=189232 Normal 634/5743 = 11.04%'),
    (189232, 0, 193767, 1.25, 0, 1, 0, 1, 1, 'Kokia Blazehoof - Havoc Crusher (One-Hand); wowhead npc=189232 Normal 72/5743 = 1.25%');
-- --- Kyrakka (entry 199790, 9 items, 4970/8351 observed drops = 59.5%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((199790, 193691),(199790, 193748),(199790, 193750),(199790, 193751),(199790, 193752),(199790, 193753),(199790, 193754),(199790, 193755),(199790, 193756));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (199790, 0, 193691, 5.88, 0, 1, 0, 1, 1, 'Kyrakka - Sky Saddle Cord (Waist); wowhead npc=190485 Normal 491/8351 = 5.88%'),
    (199790, 0, 193748, 4.41, 0, 1, 0, 1, 1, 'Kyrakka - Kyrakka''s Searing Embers (Trinket); wowhead npc=190485 Normal 368/8351 = 4.41%'),
    (199790, 0, 193750, 5.52, 0, 1, 0, 1, 1, 'Kyrakka - Wind Soarer''s Breeches (Legs); wowhead npc=190485 Normal 461/8351 = 5.52%'),
    (199790, 0, 193751, 14.48, 0, 1, 0, 1, 1, 'Kyrakka - Crown of Roaring Storms (Head); wowhead npc=190485 Normal 1209/8351 = 14.48%'),
    (199790, 0, 193752, 10.83, 0, 1, 0, 1, 1, 'Kyrakka - Galerattle Gauntlets (Hands); wowhead npc=190485 Normal 904/8351 = 10.83%'),
    (199790, 0, 193753, 12.43, 0, 1, 0, 1, 1, 'Kyrakka - Breastplate of Soaring Terror (Chest); wowhead npc=190485 Normal 1038/8351 = 12.43%'),
    (199790, 0, 193754, 5.07, 0, 1, 0, 1, 1, 'Kyrakka - Drake Rider''s Stecktarge (Shield); wowhead npc=190485 Normal 423/8351 = 5.07%'),
    (199790, 0, 193755, 0.29, 0, 1, 0, 1, 1, 'Kyrakka - Backdraft Cleaver (Two-Hand); wowhead npc=190485 Normal 24/8351 = 0.29%'),
    (199790, 0, 193756, 0.62, 0, 1, 0, 1, 1, 'Kyrakka - Skyferno Rondel (One-Hand); wowhead npc=190485 Normal 52/8351 = 0.62%');
