-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_86_world_cinderbrew_meadery_boss_gear.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154 (d17/r14 + the user'' bosses next". The file
-- `2026_09_29_76_world_cinderbrew_meadery_boss_loot.sql` gave this map''s per-NPC encounter journal - the method the user approved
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
--     (`dev-tools/wowdb2 item <id>`, ItemSparse.Display): all 12 ids exist and their names
--     agree with wowhead''s section 2, this DB''s independent per-item counts (its
--   rates do not sum to one drop per kill), so a kill can legitimately yield no
--   gear; the per-boss sums are in each section comment.
-- A KILL''s `creature_template_difficulty.LootID`, which
-- `2026_09_29_76_world_cinderbrew_meadery_boss_loot.sql` sets to `Entry` on every difficulty row (0/1/2/23), so
-- the client''s four bosses
-- are registered encounters in this tree (`instance_azure_vault.cpp`); these
-- bosses are unported content (item 138), so a kill takes the ordinary
-- `Loot::FillLoot` path - one roll per row per kill, the item to one eligible
-- looter. Either way the Chance is the per-kill chance the party sees.
-- DELIBERATELY NOT IN THIS FILE
--   * The quest-item rows - already authored by `2026_09_29_76_world_cinderbrew_meadery_boss_loot.sql`.
--   * Trash loot and the zone-wide / map-wide pools (the 7x file''s).
--   * The junk / currency / quest-starter rows every one of these pages also
--     lists (quality 0 greys, `Timewarped Badge`, `Dragon Isles Supplies`,
--     `Story of a ... Victory`), and the quality-2 pre-season pieces some pages
--     carry with a Mythic-only count. Gear only: quality 3, class 2 (weapon) or
--     4 (armor) - the set the Azure Vault file authored.
--   * The items a page lists whose observed rate belongs to another boss of the
--     same dungeon (see the Normal-partition note):
--   * Goldie Baronbottom 218523 (spawned, no client quest declaration; the guide'' own pages
--     carry one. There is no rate to take, so nothing is authored (see the report).
--   * I''s page does carry are excluded like every other page''s* item level, not the receiver''s.
-- IDEMPOTENT: the LootID UPDATE is guarded on `LootID <> Entry`, so it is a
-- no-op once the rows carry the id; the 7x file carries the same UPDATE and
-- neither is applied on the live DB at the time of writing; the loot rows are DELETEd by `(ItemType, Entry, Item)` and
-- re-INSERTed, the shape `2026_09_27_04_...sql` uses.
-- NOTHING HERE IS APPLIED BY ITS AUTHOR. The boot updater applies it; a
-- reviewer should dry-run it first, e.g.:
--   START TRANSACTION;
--   source local_sql_fixes/world/2026_09_29_86_world_cinderbrew_meadery_boss_gear.sql
--   SELECT Entry, DifficultyID, LootID FROM creature_template_difficulty
--    WHERE Entry IN (210271, 218002);          -- every row = Entry
--   SELECT Entry, COUNT(*) FROM creature_loot_template
--    WHERE ItemType = 0 AND Entry IN (210271, 218002) GROUP BY Entry;  -- 210271: 5, 218002: 7
--   ROLLBACK;
-- 1. Give the map''Brew Master Aldryr - Cinderbrew Stein (Trinket); wowhead npc=210271 Normal 113/5383 = 2.1%''Brew Master Aldryr - Crusher of the Unsettled (One-Hand); wowhead npc=210271 Normal 52/5383 = 0.97%''Brew Master Aldryr - Foam-Ridden Pauldrons (Shoulder); wowhead npc=210271 Normal 286/5383 = 5.31%''Brew Master Aldryr - Battle-Scarred Fisticuffs (Wrist); wowhead npc=210271 Normal 285/5383 = 5.29%''Brew Master Aldryr - Chef Chewie''s Towel (Back); wowhead npc=210271 Normal 1624/5383 = 30.17%''Benk Buzzbee - Ravenous Honey Buzzer (Trinket); wowhead npc=218002 Normal 364/5041 = 7.22%''Benk Buzzbee - Scalding Queenmaker''s Shiv (One-Hand); wowhead npc=218002 Normal 489/5041 = 9.7%''Benk Buzzbee - Hivebreaker''s Dipper (Two-Hand); wowhead npc=218002 Normal 141/5041 = 2.8%''Benk Buzzbee - Fuzzy Cindercuffs (Wrist); wowhead npc=218002 Normal 355/5041 = 7.04%''Benk Buzzbee - Pollen-Lugger Treads (Legs); wowhead npc=218002 Normal 233/5041 = 4.62%''Benk Buzzbee - Punctured Apiary Gloves (Hands); wowhead npc=218002 Normal 279/5041 = 5.53%''Benk Buzzbee - Fireproof Cinderbee Perch (Shoulder); wowhead npc=218002 Normal 375/5041 = 7.44%');

DELETE FROM `creature_loot_template` WHERE `ItemType`=0 AND (`Entry`, `Item`) IN ((210271, 219297), (210271, 221051), (210271, 221052), (210271, 221053), (210271, 221054), (218002, 219298), (218002, 221062), (218002, 221063), (218002, 221064), (218002, 221065), (218002, 221067), (218002, 221201));
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Chance`, `Comment`) VALUES
(210271, 0, 219297, 2.1, 'Brew Master Aldryr - Cinderbrew Stein (Trinket); wowhead npc=210271 Normal 113/5383 = 2.1%'),
(210271, 0, 221051, 0.97, 'Brew Master Aldryr - Crusher of the Unsettled (One-Hand); wowhead npc=210271 Normal 52/5383 = 0.97%'),
(210271, 0, 221052, 5.31, 'Brew Master Aldryr - Foam-Ridden Pauldrons (Shoulder); wowhead npc=210271 Normal 286/5383 = 5.31%'),
(210271, 0, 221053, 5.29, 'Brew Master Aldryr - Battle-Scarred Fisticuffs (Wrist); wowhead npc=210271 Normal 285/5383 = 5.29%'),
(210271, 0, 221054, 30.17, 'Brew Master Aldryr - Chef Chewie\'s Towel (Back); wowhead npc=210271 Normal 1624/5383 = 30.17%'),
(218002, 0, 219298, 7.22, 'Benk Buzzbee - Ravenous Honey Buzzer (Trinket); wowhead npc=218002 Normal 364/5041 = 7.22%'),
(218002, 0, 221062, 9.7, 'Benk Buzzbee - Scalding Queenmaker\'s Shiv (One-Hand); wowhead npc=218002 Normal 489/5041 = 9.7%'),
(218002, 0, 221063, 2.8, 'Benk Buzzbee - Hivebreaker\'s Dipper (Two-Hand); wowhead npc=218002 Normal 141/5041 = 2.8%'),
(218002, 0, 221064, 7.04, 'Benk Buzzbee - Fuzzy Cindercuffs (Wrist); wowhead npc=218002 Normal 355/5041 = 7.04%'),
(218002, 0, 221065, 4.62, 'Benk Buzzbee - Pollen-Lugger Treads (Legs); wowhead npc=218002 Normal 233/5041 = 4.62%'),
(218002, 0, 221067, 5.53, 'Benk Buzzbee - Punctured Apiary Gloves (Hands); wowhead npc=218002 Normal 279/5041 = 5.53%'),
(218002, 0, 221201, 7.44, 'Benk Buzzbee - Fireproof Cinderbee Perch (Shoulder); wowhead npc=218002 Normal 375/5041 = 7.44%');
