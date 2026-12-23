-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_88_world_eco_dome_aldani_boss_gear.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154 (d17/r14 + the user'' bosses next". The file
-- `2026_09_29_78_world_eco_dome_aldani_boss_loot.sql` gave this map''s per-NPC encounter journal - the method the user approved
-- (`l1`), with the audited spawned-but-undeclared bosses folded in (`l3`).
-- THE SOURCE OF EVERY NUMBER IN THIS FILE
--   * The per-NPC encounter-journal page, Normal difficulty:
--       https://www.wowhead.com/npc=<entry>/normal-encounter-journal
--     Wowhead server-renders the page''item', id: 'drops''s Normal `1108/5249` as 21.11. Every row below is therefore
--     `Chance = count / outof * 100` rounded to 2 decimals, and its Comment
--     carries the raw `count/outof` plus the difficulty, so a reviewer can
--     re-derive it from the URL above.
--   * These are wowhead''s later bosses''s* item pool, but only the boss''s Normal count. Measured across all nine maps of this
--     pass: **no item id carries a positive Normal count on two bosses of the
--     same dungeon** (Normal partitions cleanly; Heroic and Mythic repeat
--     counts across pages). Normal is thus the only difficulty whose counts
--     identify the owner - and the one the Azure Vault file used.
--   * Every item id was resolved against the client by name
--     (`dev-tools/wowdb2 item <id>`, ItemSparse.Display): all 7 ids exist and their names
--     agree with wowhead''s section 2, this DB''s independent per-item counts (its
--   rates do not sum to one drop per kill), so a kill can legitimately yield no
--   gear; the per-boss sums are in each section comment.
-- A KILL''s `creature_template_difficulty.LootID`, which
-- `2026_09_29_78_world_eco_dome_aldani_boss_loot.sql` sets to `Entry` on every difficulty row (0/1/2/23), so
-- the client''s four bosses
-- are registered encounters in this tree (`instance_azure_vault.cpp`); these
-- bosses are unported content (item 138), so a kill takes the ordinary
-- `Loot::FillLoot` path - one roll per row per kill, the item to one eligible
-- looter. Either way the Chance is the per-kill chance the party sees.
-- DELIBERATELY NOT IN THIS FILE
--   * The quest-item rows - already authored by `2026_09_29_78_world_eco_dome_aldani_boss_loot.sql`.
--   * Trash loot and the zone-wide / map-wide pools (the 7x file''s).
--   * The junk / currency / quest-starter rows every one of these pages also
--     lists (quality 0 greys, `Timewarped Badge`, `Dragon Isles Supplies`,
--     `Story of a ... Victory`), and the quality-2 pre-season pieces some pages
--     carry with a Mythic-only count. Gear only: quality 3, class 2 (weapon) or
--     4 (armor) - the set the Azure Vault file authored.
--   * The items a page lists whose observed rate belongs to another boss of the
--     same dungeon (see the Normal-partition note):
--   * A'wazj 237514 and Soul-Scribe 239058 (both spawned; the guide's step 2''bat 234933: no `creature` spawn (78 file''s* item level, not the receiver''s.
-- IDEMPOTENT: the LootID UPDATE is guarded on `LootID <> Entry`, so it is a
-- no-op once the rows carry the id; the 7x file carries the same UPDATE and
-- neither is applied on the live DB at the time of writing; the loot rows are DELETEd by `(ItemType, Entry, Item)` and
-- re-INSERTed, the shape `2026_09_27_04_...sql` uses.
-- NOTHING HERE IS APPLIED BY ITS AUTHOR. The boot updater applies it; a
-- reviewer should dry-run it first, e.g.:
--   START TRANSACTION;
--   source local_sql_fixes/world/2026_09_29_88_world_eco_dome_aldani_boss_gear.sql
--   SELECT Entry, DifficultyID, LootID FROM creature_template_difficulty
--    WHERE Entry IN (234893);          -- every row = Entry
--   SELECT Entry, COUNT(*) FROM creature_loot_template
--    WHERE ItemType = 0 AND Entry IN (234893) GROUP BY Entry;  -- 234893: 7
--   ROLLBACK;
-- 1. Give the map''Azhiccar - Swarmite''s Frenzied Pedicel (Ranged); wowhead npc=234893 Normal 2/208 = 0.96%''Azhiccar - Al''dani Attendant''s Gauze (Wrist); wowhead npc=234893 Normal 1/208 = 0.48%''Azhiccar - Mandibular Bonewhacker (One-Hand); wowhead npc=234893 Normal 5/208 = 2.4%''Azhiccar - Consumed Wastelander''s Epaulets (Shoulder); wowhead npc=234893 Normal 11/208 = 5.29%''Azhiccar - Spittle-Stained Trousers (Legs); wowhead npc=234893 Normal 8/208 = 3.85%''Azhiccar - Eco-Dome Access Bands (Wrist); wowhead npc=234893 Normal 16/208 = 7.69%''Azhiccar - Azhiccaran Parapodia (Trinket); wowhead npc=234893 Normal 4/208 = 1.92%');

DELETE FROM `creature_loot_template` WHERE `Entry`=234893 AND `ItemType`=0 AND `Item` IN (242464, 242468, 242470, 242472, 242473, 242475, 242497);
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Chance`, `Comment`) VALUES
(234893, 0, 242464, 0.96, 'Azhiccar - Swarmite\'s Frenzied Pedicel (Ranged); wowhead npc=234893 Normal 2/208 = 0.96%'),
(234893, 0, 242468, 0.48, 'Azhiccar - Al\'dani Attendant\'s Gauze (Wrist); wowhead npc=234893 Normal 1/208 = 0.48%'),
(234893, 0, 242470, 2.4, 'Azhiccar - Mandibular Bonewhacker (One-Hand); wowhead npc=234893 Normal 5/208 = 2.4%'),
(234893, 0, 242472, 5.29, 'Azhiccar - Consumed Wastelander\'s Epaulets (Shoulder); wowhead npc=234893 Normal 11/208 = 5.29%'),
(234893, 0, 242473, 3.85, 'Azhiccar - Spittle-Stained Trousers (Legs); wowhead npc=234893 Normal 8/208 = 3.85%'),
(234893, 0, 242475, 7.69, 'Azhiccar - Eco-Dome Access Bands (Wrist); wowhead npc=234893 Normal 16/208 = 7.69%'),
(234893, 0, 242497, 1.92, 'Azhiccar - Azhiccaran Parapodia (Trinket); wowhead npc=234893 Normal 4/208 = 1.92%');
