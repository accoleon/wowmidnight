-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_83_world_darkflame_cleft_boss_gear.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- ROADMAP ITEM 154 (d17/r14 + the user's 2026-09-29 decisions l1/l3/l5):
-- "boss loot first, the other modern dungeons' bosses next". The file
-- `2026_09_29_73_world_darkflame_cleft_boss_loot.sql` gave this map's spawned bosses `LootID = Entry` and the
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
--     (`dev-tools/wowdb2 item <id>`, ItemSparse.Display): all 11 ids exist and their names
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
-- `2026_09_29_73_world_darkflame_cleft_boss_loot.sql` sets to `Entry` on every difficulty row (0/1/2/23), so
-- the client's fallback chain (Keystone 8 -> Mythic 23 -> Heroic 2 -> Normal 1;
-- Timewalking 24 -> Heroic 2) reaches it. Only the Azure Vault's four bosses
-- are registered encounters in this tree (`instance_azure_vault.cpp`); these
-- bosses are unported content (item 138), so a kill takes the ordinary
-- `Loot::FillLoot` path - one roll per row per kill, the item to one eligible
-- looter. Either way the Chance is the per-kill chance the party sees.
--
-- DELIBERATELY NOT IN THIS FILE
--   * The quest-item rows - already authored by `2026_09_29_73_world_darkflame_cleft_boss_loot.sql`.
--   * Trash loot and the zone-wide / map-wide pools (the 7x file's header lists
--     those decisions; `Storm Spirit` 220737 is the Azure Vault's).
--   * The junk / currency / quest-starter rows every one of these pages also
--     lists (quality 0 greys, `Timewarped Badge`, `Dragon Isles Supplies`,
--     `Story of a ... Victory`), and the quality-2 pre-season pieces some pages
--     carry with a Mythic-only count. Gear only: quality 3, class 2 (weapon) or
--     4 (armor) - the set the Azure Vault file authored.
--   * The items a page lists whose observed rate belongs to another boss of the
--     same dungeon (see the Normal-partition note):
--   * Blazikon 208743 and The Darkness 210797: no `creature` spawn (73 file's decision
--     rows), so no row is keyed to them.
--
-- SOURCE PAGES USED IN THIS FILE
--     https://www.wowhead.com/npc=208745/normal-encounter-journal  (The Candle King)
--     https://www.wowhead.com/npc=210153/normal-encounter-journal  (Ol' Waxbeard)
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
--   source local_sql_fixes/world/2026_09_29_83_world_darkflame_cleft_boss_gear.sql
--   SELECT Entry, DifficultyID, LootID FROM creature_template_difficulty
--    WHERE Entry IN (208745, 210153);          -- every row = Entry
--   SELECT Entry, COUNT(*) FROM creature_loot_template
--    WHERE ItemType = 0 AND Entry IN (208745, 210153) GROUP BY Entry;  -- 208745: 6, 210153: 5
--   ROLLBACK;
-- ---------------------------------------------------------------------------

-- 1. Give the map's spawned bosses the loot id they are (the same guarded
--    UPDATE `2026_09_29_73_world_darkflame_cleft_boss_loot.sql` carries; on the live DB LootID is still 0 for these entries).
UPDATE `creature_template_difficulty`
   SET `LootID` = `Entry`
 WHERE `Entry` IN (208745, 210153)
   AND `LootID` <> `Entry`;

-- 2. The gear tables. `ItemType` 0 = item, `Chance` = percent (see the header),
--    `QuestRequired` 0, `LootMode` 1, `GroupId` 0 = independent rows, 1/1.

-- --- The Candle King (entry 208745, 6 items, 2158/4731 observed drops = 45.6%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((208745, 219306),(208745, 221105),(208745, 221106),(208745, 221107),(208745, 221108),(208745, 221109));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (208745, 0, 219306, 2.81, 0, 1, 0, 1, 1, 'The Candle King - Burin of the Candle King (Trinket); wowhead npc=208745 Normal 133/4731 = 2.81%'),
    (208745, 0, 221105, 2.03, 0, 1, 0, 1, 1, 'The Candle King - Dark Zone Headtaker (One-Hand); wowhead npc=208745 Normal 96/4731 = 2.03%'),
    (208745, 0, 221106, 4.02, 0, 1, 0, 1, 1, 'The Candle King - Gloomstomper''s Sabatons (Feet); wowhead npc=208745 Normal 190/4731 = 4.02%'),
    (208745, 0, 221107, 5.03, 0, 1, 0, 1, 1, 'The Candle King - Gleamkeeper''s Buckle (Waist); wowhead npc=208745 Normal 238/4731 = 5.03%'),
    (208745, 0, 221108, 5.05, 0, 1, 0, 1, 1, 'The Candle King - King''s Malicious Clutches (Hands); wowhead npc=208745 Normal 239/4731 = 5.05%'),
    (208745, 0, 221109, 26.68, 0, 1, 0, 1, 1, 'The Candle King - Candlebearer''s Shroud (Back); wowhead npc=208745 Normal 1262/4731 = 26.68%');
-- --- Ol' Waxbeard (entry 210153, 5 items, 1872/3354 observed drops = 55.8%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((210153, 219304),(210153, 221096),(210153, 221097),(210153, 221098),(210153, 221099));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (210153, 0, 219304, 4.68, 0, 1, 0, 1, 1, 'Ol'' Waxbeard - Conductor''s Wax Whistle (Trinket); wowhead npc=210153 Normal 157/3354 = 4.68%'),
    (210153, 0, 221096, 3.43, 0, 1, 0, 1, 1, 'Ol'' Waxbeard - Rail Rider''s Bisector (One-Hand); wowhead npc=210153 Normal 115/3354 = 3.43%'),
    (210153, 0, 221097, 11.3, 0, 1, 0, 1, 1, 'Ol'' Waxbeard - Arcane Scuttle (Off-Hand); wowhead npc=210153 Normal 379/3354 = 11.3%'),
    (210153, 0, 221098, 5.04, 0, 1, 0, 1, 1, 'Ol'' Waxbeard - Mole Knight''s Grimemail (Shoulder); wowhead npc=210153 Normal 169/3354 = 5.04%'),
    (210153, 0, 221099, 31.37, 0, 1, 0, 1, 1, 'Ol'' Waxbeard - Wick''s Golden Loop (Finger); wowhead npc=210153 Normal 1052/3354 = 31.37%');
