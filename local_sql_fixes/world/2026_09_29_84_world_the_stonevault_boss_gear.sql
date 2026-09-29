-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_84_world_the_stonevault_boss_gear.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- ROADMAP ITEM 154 (d17/r14 + the user's 2026-09-29 decisions l1/l3/l5):
-- "boss loot first, the other modern dungeons' bosses next". The file
-- `2026_09_29_74_world_the_stonevault_boss_loot.sql` gave this map's spawned bosses `LootID = Entry` and the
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
--     (`dev-tools/wowdb2 item <id>`, ItemSparse.Display): all 27 ids exist and their names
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
-- `2026_09_29_74_world_the_stonevault_boss_loot.sql` sets to `Entry` on every difficulty row (0/1/2/23), so
-- the client's fallback chain (Keystone 8 -> Mythic 23 -> Heroic 2 -> Normal 1;
-- Timewalking 24 -> Heroic 2) reaches it. Only the Azure Vault's four bosses
-- are registered encounters in this tree (`instance_azure_vault.cpp`); these
-- bosses are unported content (item 138), so a kill takes the ordinary
-- `Loot::FillLoot` path - one roll per row per kill, the item to one eligible
-- looter. Either way the Chance is the per-kill chance the party sees.
--
-- DELIBERATELY NOT IN THIS FILE
--   * The quest-item rows - already authored by `2026_09_29_74_world_the_stonevault_boss_loot.sql`.
--   * Trash loot and the zone-wide / map-wide pools (the 7x file's header lists
--     those decisions; `Storm Spirit` 220737 is the Azure Vault's).
--   * The junk / currency / quest-starter rows every one of these pages also
--     lists (quality 0 greys, `Timewarped Badge`, `Dragon Isles Supplies`,
--     `Story of a ... Victory`), and the quality-2 pre-season pieces some pages
--     carry with a Mythic-only count. Gear only: quality 3, class 2 (weapon) or
--     4 (armor) - the set the Azure Vault file authored.
--   * The items a page lists whose observed rate belongs to another boss of the
--     same dungeon (see the Normal-partition note):
--       - 213119 (Void Speaker Eirich) lists 28 and owns 7 (the other 21 are the map's other bosses' items)
--   * Void Speaker Eirich's page lists all 28 Stonevault items but carries only 7 of her
--     own Normal counts; the other 21 belong to E.D.N.A., Skarmorak and Speaker Brokk and
--     are authored above under their own entries - none is duplicated here.
--   * Speaker Dorlita 213216 (spawned, no client quest declaration): her page lists the
--     same six Master Machinists items as Speaker Brokk 213217, but every one of them
--     carries **no observation** (-2/0) on her page - the encounter's observed rates are
--     the 213217 rows above (`npc=213217 Normal`). Since the guide's step 3 kills BOTH
--     units of that encounter, a second copy under 213216 would roll the encounter's loot
--     twice, so it is deliberately NOT authored. This is the l3 triage verdict; see the
--     file's report.
--
-- SOURCE PAGES USED IN THIS FILE
--     https://www.wowhead.com/npc=210108/normal-encounter-journal  (E.D.N.A.)
--     https://www.wowhead.com/npc=210156/normal-encounter-journal  (Skarmorak)
--     https://www.wowhead.com/npc=213119/normal-encounter-journal  (Void Speaker Eirich)
--     https://www.wowhead.com/npc=213217/normal-encounter-journal  (Speaker Brokk)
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
--   source local_sql_fixes/world/2026_09_29_84_world_the_stonevault_boss_gear.sql
--   SELECT Entry, DifficultyID, LootID FROM creature_template_difficulty
--    WHERE Entry IN (210108, 210156, 213119, 213217);          -- every row = Entry
--   SELECT Entry, COUNT(*) FROM creature_loot_template
--    WHERE ItemType = 0 AND Entry IN (210108, 210156, 213119, 213217) GROUP BY Entry;  -- 210108: 7, 210156: 7, 213119: 7, 213217: 6
--   ROLLBACK;
-- ---------------------------------------------------------------------------

-- 1. Give the map's spawned bosses the loot id they are (the same guarded
--    UPDATE `2026_09_29_74_world_the_stonevault_boss_loot.sql` carries; on the live DB LootID is still 0 for these entries).
UPDATE `creature_template_difficulty`
   SET `LootID` = `Entry`
 WHERE `Entry` IN (210108, 210156, 213119, 213217)
   AND `LootID` <> `Entry`;

-- 2. The gear tables. `ItemType` 0 = item, `Chance` = percent (see the header),
--    `QuestRequired` 0, `LootMode` 1, `GroupId` 0 = independent rows, 1/1.

-- --- E.D.N.A. (entry 210108, 7 items, 5769/9310 observed drops = 62.0%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((210108, 219315),(210108, 221073),(210108, 221074),(210108, 221075),(210108, 221076),(210108, 221077),(210108, 221078));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (210108, 0, 219315, 3.87, 0, 1, 0, 1, 1, 'E.D.N.A. - Refracting Aggression Module (Trinket); wowhead npc=210108 Normal 360/9310 = 3.87%'),
    (210108, 0, 221073, 3.65, 0, 1, 0, 1, 1, 'E.D.N.A. - Earthen Nullification Aegis (Shield); wowhead npc=210108 Normal 340/9310 = 3.65%'),
    (210108, 0, 221074, 1.55, 0, 1, 0, 1, 1, 'E.D.N.A. - Augmented Refractor Cannon (Ranged); wowhead npc=210108 Normal 144/9310 = 1.55%'),
    (210108, 0, 221075, 5.88, 0, 1, 0, 1, 1, 'E.D.N.A. - Reinforced Anti-Intruder Chainmail (Waist); wowhead npc=210108 Normal 547/9310 = 5.88%'),
    (210108, 0, 221076, 7.02, 0, 1, 0, 1, 1, 'E.D.N.A. - E.D.N.A. Stabilizers (Legs); wowhead npc=210108 Normal 654/9310 = 7.02%'),
    (210108, 0, 221077, 37.53, 0, 1, 0, 1, 1, 'E.D.N.A. - "Emergency Stop" Keychain (Neck); wowhead npc=210108 Normal 3494/9310 = 37.53%'),
    (210108, 0, 221078, 2.47, 0, 1, 0, 1, 1, 'E.D.N.A. - Endoskeletal Polecrank (Two-Hand); wowhead npc=210108 Normal 230/9310 = 2.47%');
-- --- Skarmorak (entry 210156, 7 items, 5107/8079 observed drops = 63.2%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((210156, 219300),(210156, 221079),(210156, 221080),(210156, 221081),(210156, 221082),(210156, 221083),(210156, 221084));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (210156, 0, 219300, 8.23, 0, 1, 0, 1, 1, 'Skarmorak - Skarmorak Shard (Trinket); wowhead npc=210156 Normal 665/8079 = 8.23%'),
    (210156, 0, 221079, 9.88, 0, 1, 0, 1, 1, 'Skarmorak - Crystal-Fissure Girdle (Waist); wowhead npc=210156 Normal 798/8079 = 9.88%'),
    (210156, 0, 221080, 9.75, 0, 1, 0, 1, 1, 'Skarmorak - Corpseleecher Grips (Hands); wowhead npc=210156 Normal 788/8079 = 9.75%'),
    (210156, 0, 221081, 13.7, 0, 1, 0, 1, 1, 'Skarmorak - Guise of the Construct (Head); wowhead npc=210156 Normal 1107/8079 = 13.7%'),
    (210156, 0, 221082, 13.33, 0, 1, 0, 1, 1, 'Skarmorak - Tainted Earthshard Walkers (Feet); wowhead npc=210156 Normal 1077/8079 = 13.33%'),
    (210156, 0, 221083, 6.37, 0, 1, 0, 1, 1, 'Skarmorak - Wardbreaker of the Fractured (Two-Hand); wowhead npc=210156 Normal 515/8079 = 6.37%'),
    (210156, 0, 221084, 1.94, 0, 1, 0, 1, 1, 'Skarmorak - Skardyn Mercybringer (One-Hand); wowhead npc=210156 Normal 157/8079 = 1.94%');
-- --- Void Speaker Eirich (entry 213119, 7 items, 9893/12562 observed drops = 78.8%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((213119, 219303),(213119, 221089),(213119, 221090),(213119, 221091),(213119, 221092),(213119, 221094),(213119, 221095));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (213119, 0, 219303, 22.95, 0, 1, 0, 1, 1, 'Void Speaker Eirich - High Speaker''s Accretion (Trinket); wowhead npc=213119 Normal 2883/12562 = 22.95%'),
    (213119, 0, 221089, 6.01, 0, 1, 0, 1, 1, 'Void Speaker Eirich - Silver-Tongued Boltcaster (Ranged); wowhead npc=213119 Normal 755/12562 = 6.01%'),
    (213119, 0, 221090, 5.53, 0, 1, 0, 1, 1, 'Void Speaker Eirich - Eirich''s Fist of Deception (One-Hand); wowhead npc=213119 Normal 695/12562 = 5.53%'),
    (213119, 0, 221091, 5.44, 0, 1, 0, 1, 1, 'Void Speaker Eirich - Cutting-Edge Sermon (One-Hand); wowhead npc=213119 Normal 684/12562 = 5.44%'),
    (213119, 0, 221092, 15.91, 0, 1, 0, 1, 1, 'Void Speaker Eirich - Legplates of Broken Trust (Legs); wowhead npc=213119 Normal 1999/12562 = 15.91%'),
    (213119, 0, 221094, 13.65, 0, 1, 0, 1, 1, 'Void Speaker Eirich - Whispering Umbral Mantle (Shoulder); wowhead npc=213119 Normal 1715/12562 = 13.65%'),
    (213119, 0, 221095, 9.25, 0, 1, 0, 1, 1, 'Void Speaker Eirich - Shadowed Orator''s Tunic (Chest); wowhead npc=213119 Normal 1162/12562 = 9.25%');
-- --- Speaker Brokk (entry 213217, 6 items, 5707/8844 observed drops = 64.5%) ---
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((213217, 219301),(213217, 219302),(213217, 221085),(213217, 221086),(213217, 221087),(213217, 221088));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (213217, 0, 219301, 7.3, 0, 1, 0, 1, 1, 'Speaker Brokk - Overclocked Gear-a-Rang Launcher (Trinket); wowhead npc=213217 Normal 646/8844 = 7.3%'),
    (213217, 0, 219302, 3.56, 0, 1, 0, 1, 1, 'Speaker Brokk - Scrapsinger''s Symphony (Trinket); wowhead npc=213217 Normal 315/8844 = 3.56%'),
    (213217, 0, 221085, 10.52, 0, 1, 0, 1, 1, 'Speaker Brokk - Melodious Iron Songspire (Two-Hand); wowhead npc=213217 Normal 930/8844 = 10.52%'),
    (213217, 0, 221086, 6.93, 0, 1, 0, 1, 1, 'Speaker Brokk - Machinist''s Searing Handguards (Hands); wowhead npc=213217 Normal 613/8844 = 6.93%'),
    (213217, 0, 221087, 4.61, 0, 1, 0, 1, 1, 'Speaker Brokk - Dorlita''s Safety Belt (Waist); wowhead npc=213217 Normal 408/8844 = 4.61%'),
    (213217, 0, 221088, 31.6, 0, 1, 0, 1, 1, 'Speaker Brokk - Anvilhide Cape (Back); wowhead npc=213217 Normal 2795/8844 = 31.6%');
