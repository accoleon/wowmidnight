-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_82_world_priory_of_the_sacred_flame_boss_gear.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- ROADMAP ITEM 154 (d17/r14 + the user's 2026-09-29 decisions l1/l3/l5):
-- "boss loot first, the other modern dungeons' bosses next". The file
-- `2026_09_29_72_world_priory_of_the_sacred_flame_boss_loot.sql` gave this map's spawned bosses `LootID = Entry` and the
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
--     (`dev-tools/wowdb2 item <id>`, ItemSparse.Display): all 21 ids exist and their names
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
-- `2026_09_29_72_world_priory_of_the_sacred_flame_boss_loot.sql` sets to `Entry` on every difficulty row (0/1/2/23), so
-- the client's fallback chain (Keystone 8 -> Mythic 23 -> Heroic 2 -> Normal 1;
-- Timewalking 24 -> Heroic 2) reaches it. Only the Azure Vault's four bosses
-- are registered encounters in this tree (`instance_azure_vault.cpp`); these
-- bosses are unported content (item 138), so a kill takes the ordinary
-- `Loot::FillLoot` path - one roll per row per kill, the item to one eligible
-- looter. Either way the Chance is the per-kill chance the party sees.
--
-- DELIBERATELY NOT IN THIS FILE
--   * The quest-item rows - already authored by `2026_09_29_72_world_priory_of_the_sacred_flame_boss_loot.sql`.
--   * Trash loot and the zone-wide / map-wide pools (the 7x file's header lists
--     those decisions; `Storm Spirit` 220737 is the Azure Vault's).
--   * The junk / currency / quest-starter rows every one of these pages also
--     lists (quality 0 greys, `Timewarped Badge`, `Dragon Isles Supplies`,
--     `Story of a ... Victory`), and the quality-2 pre-season pieces some pages
--     carry with a Mythic-only count. Gear only: quality 3, class 2 (weapon) or
--     4 (armor) - the set the Azure Vault file authored.
--   * The items a page lists whose observed rate belongs to another boss of the
--     same dungeon (see the Normal-partition note):
--       - 207940 (Prioress Murrpray) lists 21 and owns 8 (the other 13 are the map's other bosses' items)
--   * Prioress Murrpray's page lists all 21 Priory items but carries only 8 of her own
--     Normal counts; the other 13 belong to Baron Braunpyke and Captain Dailcry and are
--     authored above under their own entries - none of them is duplicated here.
--   * Wonder if the map's other encounters (the Arathi trash, item 154's trash half) are
--     left to their own pass.
--
-- SOURCE PAGES USED IN THIS FILE
--     https://www.wowhead.com/npc=207939/normal-encounter-journal  (Baron Braunpyke)
--     https://www.wowhead.com/npc=207940/normal-encounter-journal  (Prioress Murrpray)
--     https://www.wowhead.com/npc=207946/normal-encounter-journal  (Captain Dailcry)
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
--   source local_sql_fixes/world/2026_09_29_82_world_priory_of_the_sacred_flame_boss_gear.sql
--   SELECT Entry, DifficultyID, LootID FROM creature_template_difficulty
--    WHERE Entry IN (207939, 207940, 207946);          -- every row = Entry
--   SELECT Entry, COUNT(*) FROM creature_loot_template
--    WHERE ItemType = 0 AND Entry IN (207939, 207940, 207946) GROUP BY Entry;  -- 207939: 6, 207940: 8, 207946: 7
--   ROLLBACK;
-- ---------------------------------------------------------------------------

-- 1. Give the map's spawned bosses the loot id they are (the same guarded
--    UPDATE `2026_09_29_72_world_priory_of_the_sacred_flame_boss_loot.sql` carries; on the live DB LootID is still 0 for these entries).
UPDATE `creature_template_difficulty`
   SET `LootID` = `Entry`
 WHERE `Entry` IN (207939, 207940, 207946)
   AND `LootID` <> `Entry`;

-- 2. The gear tables. `ItemType` 0 = item, `Chance` = percent (see the header),
--    `QuestRequired` 0, `LootMode` 1, `GroupId` 0 = independent rows, 1/1.

-- --- Baron Braunpyke (entry 207939, 6 items, 5681/8704 observed drops = 65.3%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((207939, 219309),(207939, 221122),(207939, 221123),(207939, 221124),(207939, 221125),(207939, 221126));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (207939, 0, 219309, 5.32, 0, 1, 0, 1, 1, 'Baron Braunpyke - Tome of Light''s Devotion (Trinket); wowhead npc=207939 Normal 463/8704 = 5.32%'),
    (207939, 0, 221122, 11.4, 0, 1, 0, 1, 1, 'Baron Braunpyke - Hand of Beledar (One-Hand); wowhead npc=207939 Normal 992/8704 = 11.4%'),
    (207939, 0, 221123, 13.49, 0, 1, 0, 1, 1, 'Baron Braunpyke - Devoted Plate Walkers (Feet); wowhead npc=207939 Normal 1174/8704 = 13.49%'),
    (207939, 0, 221124, 11.28, 0, 1, 0, 1, 1, 'Baron Braunpyke - Consecrated Baron''s Bindings (Wrist); wowhead npc=207939 Normal 982/8704 = 11.28%'),
    (207939, 0, 221125, 11.41, 0, 1, 0, 1, 1, 'Baron Braunpyke - Helm of the Righteous Crusade (Head); wowhead npc=207939 Normal 993/8704 = 11.41%'),
    (207939, 0, 221126, 12.37, 0, 1, 0, 1, 1, 'Baron Braunpyke - Zealous Warden''s Raiment (Chest); wowhead npc=207939 Normal 1077/8704 = 12.37%');
-- --- Prioress Murrpray (entry 207940, 8 items, 9037/11386 observed drops = 79.4%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((207940, 219310),(207940, 221127),(207940, 221128),(207940, 221129),(207940, 221130),(207940, 221131),(207940, 221200),(207940, 221203));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (207940, 0, 219310, 4.65, 0, 1, 0, 1, 1, 'Prioress Murrpray - Bursting Lightshard (Trinket); wowhead npc=207940 Normal 529/11386 = 4.65%'),
    (207940, 0, 221127, 4.87, 0, 1, 0, 1, 1, 'Prioress Murrpray - Emberbrand Zweihander (Two-Hand); wowhead npc=207940 Normal 555/11386 = 4.87%'),
    (207940, 0, 221128, 1.91, 0, 1, 0, 1, 1, 'Prioress Murrpray - Starforged Seraph''s Mace (One-Hand); wowhead npc=207940 Normal 217/11386 = 1.91%'),
    (207940, 0, 221129, 8.33, 0, 1, 0, 1, 1, 'Prioress Murrpray - Divine Pyrewalkers (Legs); wowhead npc=207940 Normal 949/11386 = 8.33%'),
    (207940, 0, 221130, 8.89, 0, 1, 0, 1, 1, 'Prioress Murrpray - Seraphic Wraps of the Ordained (Chest); wowhead npc=207940 Normal 1012/11386 = 8.89%'),
    (207940, 0, 221131, 9.15, 0, 1, 0, 1, 1, 'Prioress Murrpray - Elysian Flame Crown (Head); wowhead npc=207940 Normal 1042/11386 = 9.15%'),
    (207940, 0, 221200, 32.98, 0, 1, 0, 1, 1, 'Prioress Murrpray - Radiant Necromancer''s Band (Finger); wowhead npc=207940 Normal 3755/11386 = 32.98%'),
    (207940, 0, 221203, 8.59, 0, 1, 0, 1, 1, 'Prioress Murrpray - Reanimator''s Pyreforged Shoulders (Shoulder); wowhead npc=207940 Normal 978/11386 = 8.59%');
-- --- Captain Dailcry (entry 207946, 7 items, 5188/8125 observed drops = 63.9%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((207946, 219308),(207946, 221116),(207946, 221117),(207946, 221118),(207946, 221119),(207946, 221120),(207946, 221121));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (207946, 0, 219308, 28.04, 0, 1, 0, 1, 1, 'Captain Dailcry - Signet of the Priory (Trinket); wowhead npc=207946 Normal 2278/8125 = 28.04%'),
    (207946, 0, 221116, 2.2, 0, 1, 0, 1, 1, 'Captain Dailcry - Glorious Defender''s Poleaxe (Two-Hand); wowhead npc=207946 Normal 179/8125 = 2.2%'),
    (207946, 0, 221117, 4.14, 0, 1, 0, 1, 1, 'Captain Dailcry - Sanctified Priory Wall (Shield); wowhead npc=207946 Normal 336/8125 = 4.14%'),
    (207946, 0, 221118, 7.85, 0, 1, 0, 1, 1, 'Captain Dailcry - Flameforged Armguard (Wrist); wowhead npc=207946 Normal 638/8125 = 7.85%'),
    (207946, 0, 221119, 6.44, 0, 1, 0, 1, 1, 'Captain Dailcry - Holybound Grips (Hands); wowhead npc=207946 Normal 523/8125 = 6.44%'),
    (207946, 0, 221120, 7.73, 0, 1, 0, 1, 1, 'Captain Dailcry - Stalwart Guardian''s Boots (Feet); wowhead npc=207946 Normal 628/8125 = 7.73%'),
    (207946, 0, 221121, 7.46, 0, 1, 0, 1, 1, 'Captain Dailcry - Honorbound Retainer''s Sash (Waist); wowhead npc=207946 Normal 606/8125 = 7.46%');
