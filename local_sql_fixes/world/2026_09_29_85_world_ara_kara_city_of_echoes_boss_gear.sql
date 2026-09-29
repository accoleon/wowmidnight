-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_85_world_ara_kara_city_of_echoes_boss_gear.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- ROADMAP ITEM 154 (d17/r14 + the user's 2026-09-29 decisions l1/l3/l5):
-- "boss loot first, the other modern dungeons' bosses next". The file
-- `2026_09_29_75_world_ara_kara_city_of_echoes_boss_loot.sql` gave this map's spawned bosses `LootID = Entry` and the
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
--     (`dev-tools/wowdb2 item <id>`, ItemSparse.Display): all 15 ids exist and their names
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
-- `2026_09_29_75_world_ara_kara_city_of_echoes_boss_loot.sql` sets to `Entry` on every difficulty row (0/1/2/23), so
-- the client's fallback chain (Keystone 8 -> Mythic 23 -> Heroic 2 -> Normal 1;
-- Timewalking 24 -> Heroic 2) reaches it. Only the Azure Vault's four bosses
-- are registered encounters in this tree (`instance_azure_vault.cpp`); these
-- bosses are unported content (item 138), so a kill takes the ordinary
-- `Loot::FillLoot` path - one roll per row per kill, the item to one eligible
-- looter. Either way the Chance is the per-kill chance the party sees.
--
-- DELIBERATELY NOT IN THIS FILE
--   * The quest-item rows - already authored by `2026_09_29_75_world_ara_kara_city_of_echoes_boss_loot.sql`.
--   * Trash loot and the zone-wide / map-wide pools (the 7x file's header lists
--     those decisions; `Storm Spirit` 220737 is the Azure Vault's).
--   * The junk / currency / quest-starter rows every one of these pages also
--     lists (quality 0 greys, `Timewarped Badge`, `Dragon Isles Supplies`,
--     `Story of a ... Victory`), and the quality-2 pre-season pieces some pages
--     carry with a Mythic-only count. Gear only: quality 3, class 2 (weapon) or
--     4 (armor) - the set the Azure Vault file authored.
--   * The items a page lists whose observed rate belongs to another boss of the
--     same dungeon (see the Normal-partition note):
--       - 215407 (Ki'katal the Harvester) lists 19 and owns 8 (the other 11 are the map's other bosses' items)
--   * Ki'katal's page lists all 19 Ara-Kara items but carries only 8 of its own Normal
--     counts; the other 11 belong to Anub'zekt and are authored above.
--   * Avanoxx 213179: no `creature` spawn (75 file's decision row). Rasha'nan 224552
--     (spawned twice on this map by an anomaly; its encounter is map 2662's) has 14
--     wowhead drop rows and **zero** gear, and the guide has no kill step for it here - it
--     is out of this file's scope.
--
-- SOURCE PAGES USED IN THIS FILE
--     https://www.wowhead.com/npc=215405/normal-encounter-journal  (Anub'zekt)
--     https://www.wowhead.com/npc=215407/normal-encounter-journal  (Ki'katal the Harvester)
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
--   source local_sql_fixes/world/2026_09_29_85_world_ara_kara_city_of_echoes_boss_gear.sql
--   SELECT Entry, DifficultyID, LootID FROM creature_template_difficulty
--    WHERE Entry IN (215405, 215407);          -- every row = Entry
--   SELECT Entry, COUNT(*) FROM creature_loot_template
--    WHERE ItemType = 0 AND Entry IN (215405, 215407) GROUP BY Entry;  -- 215405: 7, 215407: 8
--   ROLLBACK;
-- ---------------------------------------------------------------------------

-- 1. Give the map's spawned bosses the loot id they are (the same guarded
--    UPDATE `2026_09_29_75_world_ara_kara_city_of_echoes_boss_loot.sql` carries; on the live DB LootID is still 0 for these entries).
UPDATE `creature_template_difficulty`
   SET `LootID` = `Entry`
 WHERE `Entry` IN (215405, 215407)
   AND `LootID` <> `Entry`;

-- 2. The gear tables. `ItemType` 0 = item, `Chance` = percent (see the header),
--    `QuestRequired` 0, `LootMode` 1, `GroupId` 0 = independent rows, 1/1.

-- --- Anub'zekt (entry 215405, 7 items, 3409/5412 observed drops = 63.0%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((215405, 219315),(215405, 219316),(215405, 221154),(215405, 221155),(215405, 221156),(215405, 221157),(215405, 221158));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (215405, 0, 219315, 0.57, 0, 1, 0, 1, 1, 'Anub''zekt - Refracting Aggression Module (Trinket); wowhead npc=215405 Normal 31/5412 = 0.57%'),
    (215405, 0, 219316, 3.46, 0, 1, 0, 1, 1, 'Anub''zekt - Ceaseless Swarmgland (Trinket); wowhead npc=215405 Normal 187/5412 = 3.46%'),
    (215405, 0, 221154, 30.14, 0, 1, 0, 1, 1, 'Anub''zekt - Swarmcaller''s Shroud (Back); wowhead npc=215405 Normal 1631/5412 = 30.14%'),
    (215405, 0, 221155, 8.06, 0, 1, 0, 1, 1, 'Anub''zekt - Swarm Monarch''s Spaulders (Shoulder); wowhead npc=215405 Normal 436/5412 = 8.06%'),
    (215405, 0, 221156, 6.67, 0, 1, 0, 1, 1, 'Anub''zekt - Cryptbound Headpiece (Head); wowhead npc=215405 Normal 361/5412 = 6.67%'),
    (215405, 0, 221157, 7.61, 0, 1, 0, 1, 1, 'Anub''zekt - Unbreakable Beetlebane Bindings (Wrist); wowhead npc=215405 Normal 412/5412 = 7.61%'),
    (215405, 0, 221158, 6.49, 0, 1, 0, 1, 1, 'Anub''zekt - Burrower''s Cinch (Waist); wowhead npc=215405 Normal 351/5412 = 6.49%');
-- --- Ki'katal the Harvester (entry 215407, 8 items, 9021/11351 observed drops = 79.5%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((215407, 219317),(215407, 221159),(215407, 221160),(215407, 221161),(215407, 221162),(215407, 221163),(215407, 221164),(215407, 221165));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (215407, 0, 219317, 21.28, 0, 1, 0, 1, 1, 'Ki''katal the Harvester - Harvester''s Edict (Trinket); wowhead npc=215407 Normal 2416/11351 = 21.28%'),
    (215407, 0, 221159, 2.69, 0, 1, 0, 1, 1, 'Ki''katal the Harvester - Harvester''s Interdiction (Two-Hand); wowhead npc=215407 Normal 305/11351 = 2.69%'),
    (215407, 0, 221160, 1.37, 0, 1, 0, 1, 1, 'Ki''katal the Harvester - Blight Hunter''s Scalpelglaive (One-Hand); wowhead npc=215407 Normal 156/11351 = 1.37%'),
    (215407, 0, 221161, 20.54, 0, 1, 0, 1, 1, 'Ki''katal the Harvester - Experimental Goresilk Chestguard (Chest); wowhead npc=215407 Normal 2332/11351 = 20.54%'),
    (215407, 0, 221162, 7.61, 0, 1, 0, 1, 1, 'Ki''katal the Harvester - Claws of Tainted Ichor (Hands); wowhead npc=215407 Normal 864/11351 = 7.61%'),
    (215407, 0, 221163, 7.52, 0, 1, 0, 1, 1, 'Ki''katal the Harvester - Whispering Mask (Head); wowhead npc=215407 Normal 854/11351 = 7.52%'),
    (215407, 0, 221164, 6.24, 0, 1, 0, 1, 1, 'Ki''katal the Harvester - Archaic Venomancer''s Legwraps (Legs); wowhead npc=215407 Normal 708/11351 = 6.24%'),
    (215407, 0, 221165, 12.21, 0, 1, 0, 1, 1, 'Ki''katal the Harvester - Unceremonious Bloodletter (One-Hand); wowhead npc=215407 Normal 1386/11351 = 12.21%');
