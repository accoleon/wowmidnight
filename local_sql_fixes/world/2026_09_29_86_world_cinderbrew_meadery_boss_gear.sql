-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_86_world_cinderbrew_meadery_boss_gear.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- ROADMAP ITEM 154 (d17/r14 + the user's 2026-09-29 decisions l1/l3/l5):
-- "boss loot first, the other modern dungeons' bosses next". The file
-- `2026_09_29_76_world_cinderbrew_meadery_boss_loot.sql` gave this map's spawned bosses `LootID = Entry` and the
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
--     (`dev-tools/wowdb2 item <id>`, ItemSparse.Display): all 12 ids exist and their names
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
-- `2026_09_29_76_world_cinderbrew_meadery_boss_loot.sql` sets to `Entry` on every difficulty row (0/1/2/23), so
-- the client's fallback chain (Keystone 8 -> Mythic 23 -> Heroic 2 -> Normal 1;
-- Timewalking 24 -> Heroic 2) reaches it. Only the Azure Vault's four bosses
-- are registered encounters in this tree (`instance_azure_vault.cpp`); these
-- bosses are unported content (item 138), so a kill takes the ordinary
-- `Loot::FillLoot` path - one roll per row per kill, the item to one eligible
-- looter. Either way the Chance is the per-kill chance the party sees.
--
-- DELIBERATELY NOT IN THIS FILE
--   * The quest-item rows - already authored by `2026_09_29_76_world_cinderbrew_meadery_boss_loot.sql`.
--   * Trash loot and the zone-wide / map-wide pools (the 7x file's header lists
--     those decisions; `Storm Spirit` 220737 is the Azure Vault's).
--   * The junk / currency / quest-starter rows every one of these pages also
--     lists (quality 0 greys, `Timewarped Badge`, `Dragon Isles Supplies`,
--     `Story of a ... Victory`), and the quality-2 pre-season pieces some pages
--     carry with a Mythic-only count. Gear only: quality 3, class 2 (weapon) or
--     4 (armor) - the set the Azure Vault file authored.
--   * The items a page lists whose observed rate belongs to another boss of the
--     same dungeon (see the Normal-partition note):
--   * Goldie Baronbottom 218523 (spawned, no client quest declaration; the guide's step 3
--     kills her): her page lists a complete seven-item gear set (219299, 221068-221072,
--     221198) but wowhead carries **no observation at all** for any of them on any
--     difficulty (every mode -2/0), and no other page on the map or the items' own pages
--     carry one. There is no rate to take, so nothing is authored (see the report).
--   * I'pa 222951 (spawned, no client quest declaration; guide step 1): `npc=222951` has
--     **no drop rows at all** (0), so there is nothing to source.
--   * The junk/quest rows Goldie's page does carry are excluded like every other page's.
--
-- SOURCE PAGES USED IN THIS FILE
--     https://www.wowhead.com/npc=210271/normal-encounter-journal  (Brew Master Aldryr)
--     https://www.wowhead.com/npc=218002/normal-encounter-journal  (Benk Buzzbee)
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
--   source local_sql_fixes/world/2026_09_29_86_world_cinderbrew_meadery_boss_gear.sql
--   SELECT Entry, DifficultyID, LootID FROM creature_template_difficulty
--    WHERE Entry IN (210271, 218002);          -- every row = Entry
--   SELECT Entry, COUNT(*) FROM creature_loot_template
--    WHERE ItemType = 0 AND Entry IN (210271, 218002) GROUP BY Entry;  -- 210271: 5, 218002: 7
--   ROLLBACK;
-- ---------------------------------------------------------------------------

-- 1. Give the map's spawned bosses the loot id they are (the same guarded
--    UPDATE `2026_09_29_76_world_cinderbrew_meadery_boss_loot.sql` carries; on the live DB LootID is still 0 for these entries).
UPDATE `creature_template_difficulty`
   SET `LootID` = `Entry`
 WHERE `Entry` IN (210271, 218002)
   AND `LootID` <> `Entry`;

-- 2. The gear tables. `ItemType` 0 = item, `Chance` = percent (see the header),
--    `QuestRequired` 0, `LootMode` 1, `GroupId` 0 = independent rows, 1/1.

-- --- Brew Master Aldryr (entry 210271, 5 items, 2360/5383 observed drops = 43.8%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((210271, 219297),(210271, 221051),(210271, 221052),(210271, 221053),(210271, 221054));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (210271, 0, 219297, 2.1, 0, 1, 0, 1, 1, 'Brew Master Aldryr - Cinderbrew Stein (Trinket); wowhead npc=210271 Normal 113/5383 = 2.1%'),
    (210271, 0, 221051, 0.97, 0, 1, 0, 1, 1, 'Brew Master Aldryr - Crusher of the Unsettled (One-Hand); wowhead npc=210271 Normal 52/5383 = 0.97%'),
    (210271, 0, 221052, 5.31, 0, 1, 0, 1, 1, 'Brew Master Aldryr - Foam-Ridden Pauldrons (Shoulder); wowhead npc=210271 Normal 286/5383 = 5.31%'),
    (210271, 0, 221053, 5.29, 0, 1, 0, 1, 1, 'Brew Master Aldryr - Battle-Scarred Fisticuffs (Wrist); wowhead npc=210271 Normal 285/5383 = 5.29%'),
    (210271, 0, 221054, 30.17, 0, 1, 0, 1, 1, 'Brew Master Aldryr - Chef Chewie''s Towel (Back); wowhead npc=210271 Normal 1624/5383 = 30.17%');
-- --- Benk Buzzbee (entry 218002, 7 items, 2236/5041 observed drops = 44.4%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((218002, 219298),(218002, 221062),(218002, 221063),(218002, 221064),(218002, 221065),(218002, 221067),(218002, 221201));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (218002, 0, 219298, 7.22, 0, 1, 0, 1, 1, 'Benk Buzzbee - Ravenous Honey Buzzer (Trinket); wowhead npc=218002 Normal 364/5041 = 7.22%'),
    (218002, 0, 221062, 9.7, 0, 1, 0, 1, 1, 'Benk Buzzbee - Scalding Queenmaker''s Shiv (One-Hand); wowhead npc=218002 Normal 489/5041 = 9.7%'),
    (218002, 0, 221063, 2.8, 0, 1, 0, 1, 1, 'Benk Buzzbee - Hivebreaker''s Dipper (Two-Hand); wowhead npc=218002 Normal 141/5041 = 2.8%'),
    (218002, 0, 221064, 7.04, 0, 1, 0, 1, 1, 'Benk Buzzbee - Fuzzy Cindercuffs (Wrist); wowhead npc=218002 Normal 355/5041 = 7.04%'),
    (218002, 0, 221065, 4.62, 0, 1, 0, 1, 1, 'Benk Buzzbee - Pollen-Lugger Treads (Legs); wowhead npc=218002 Normal 233/5041 = 4.62%'),
    (218002, 0, 221067, 5.53, 0, 1, 0, 1, 1, 'Benk Buzzbee - Punctured Apiary Gloves (Hands); wowhead npc=218002 Normal 279/5041 = 5.53%'),
    (218002, 0, 221201, 7.44, 0, 1, 0, 1, 1, 'Benk Buzzbee - Fireproof Cinderbee Perch (Shoulder); wowhead npc=218002 Normal 375/5041 = 7.44%');
