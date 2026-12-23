-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_80_world_ruby_life_pools_boss_gear.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154 (d17/r14 + the user'' bosses next". The file
-- `2026_09_29_70_world_ruby_life_pools_boss_loot.sql` gave this map''s per-NPC encounter journal - the method the user approved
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
--     (`dev-tools/wowdb2 item <id>`, ItemSparse.Display): all 20 ids exist and their names
--     agree with wowhead''s section 2, this DB''s independent per-item counts (its
--   rates do not sum to one drop per kill), so a kill can legitimately yield no
--   gear; the per-boss sums are in each section comment.
-- A KILL''s `creature_template_difficulty.LootID`, which
-- `2026_09_29_70_world_ruby_life_pools_boss_loot.sql` sets to `Entry` on every difficulty row (0/1/2/23), so
-- the client''s four bosses
-- are registered encounters in this tree (`instance_azure_vault.cpp`); these
-- bosses are unported content (item 138), so a kill takes the ordinary
-- `Loot::FillLoot` path - one roll per row per kill, the item to one eligible
-- looter. Either way the Chance is the per-kill chance the party sees.
-- DELIBERATELY NOT IN THIS FILE
--   * The quest-item rows - already authored by `2026_09_29_70_world_ruby_life_pools_boss_loot.sql`.
--   * Trash loot and the zone-wide / map-wide pools (the 7x file''s).
--   * The junk / currency / quest-starter rows every one of these pages also
--     lists (quality 0 greys, `Timewarped Badge`, `Dragon Isles Supplies`,
--     `Story of a ... Victory`), and the quality-2 pre-season pieces some pages
--     carry with a Mythic-only count. Gear only: quality 3, class 2 (weapon) or
--     4 (armor) - the set the Azure Vault file authored.
--   * The items a page lists whose observed rate belongs to another boss of the
--     same dungeon (see the Normal-partition note):
--   * Kyrakka (199790) is one half of the client''s decision row),
--     and wowhead attributes the encounter's observed drops to Erkhart's page - its
--     Normal counts are the exact nine items Kyrakka''s rows cite `npc=190485` and are the encounter''s* item level, not the receiver''s.
-- IDEMPOTENT: the LootID UPDATE is guarded on `LootID <> Entry`, so it is a
-- no-op once the rows carry the id; the 7x file carries the same UPDATE and
-- neither is applied on the live DB at the time of writing; the loot rows are DELETEd by `(ItemType, Entry, Item)` and
-- re-INSERTed, the shape `2026_09_27_04_...sql` uses.
-- NOTHING HERE IS APPLIED BY ITS AUTHOR. The boot updater applies it; a
-- reviewer should dry-run it first, e.g.:
--   START TRANSACTION;
--   source local_sql_fixes/world/2026_09_29_80_world_ruby_life_pools_boss_gear.sql
--   SELECT Entry, DifficultyID, LootID FROM creature_template_difficulty
--    WHERE Entry IN (188252, 189232, 199790);          -- every row = Entry
--   SELECT Entry, COUNT(*) FROM creature_loot_template
--    WHERE ItemType = 0 AND Entry IN (188252, 189232, 199790) GROUP BY Entry;  -- 188252: 5, 189232: 6, 199790: 9
--   ROLLBACK;
-- 1. Give the map''Melidrussa Chillworn - Scaleguard''s Stalwart Greatboots (Feet); wowhead npc=188252 Normal 486/5986 = 8.12%''Melidrussa Chillworn - Ruby Whelp Shell (Trinket); wowhead npc=188252 Normal 1599/5986 = 26.71%''Melidrussa Chillworn - Subjugator''s Chilling Grips (Hands); wowhead npc=188252 Normal 460/5986 = 7.68%''Melidrussa Chillworn - Egg Tender''s Leggings (Legs); wowhead npc=188252 Normal 408/5986 = 6.82%''Melidrussa Chillworn - Chillworn''s Infusion Staff (Two-Hand); wowhead npc=188252 Normal 726/5986 = 12.13%''Kokia Blazehoof - Blazebinder''s Hoof (Trinket); wowhead npc=189232 Normal 438/5743 = 7.63%''Kokia Blazehoof - Fireproof Drape (Back); wowhead npc=189232 Normal 1632/5743 = 28.42%''Kokia Blazehoof - Invader''s Firestorm Chestguard (Chest); wowhead npc=189232 Normal 380/5743 = 6.62%''Kokia Blazehoof - Blazebound Lieutenant''s Helm (Head); wowhead npc=189232 Normal 392/5743 = 6.83%''Kokia Blazehoof - Kokia''s Burnout Rod (Off-Hand); wowhead npc=189232 Normal 634/5743 = 11.04%''Kokia Blazehoof - Havoc Crusher (One-Hand); wowhead npc=189232 Normal 72/5743 = 1.25%''Kyrakka - Sky Saddle Cord (Waist); wowhead npc=190485 Normal 491/8351 = 5.88%''Kyrakka - Kyrakka''s Searing Embers (Trinket); wowhead npc=190485 Normal 368/8351 = 4.41%''Kyrakka - Wind Soarer''s Breeches (Legs); wowhead npc=190485 Normal 461/8351 = 5.52%''Kyrakka - Crown of Roaring Storms (Head); wowhead npc=190485 Normal 1209/8351 = 14.48%''Kyrakka - Galerattle Gauntlets (Hands); wowhead npc=190485 Normal 904/8351 = 10.83%''Kyrakka - Breastplate of Soaring Terror (Chest); wowhead npc=190485 Normal 1038/8351 = 12.43%''Kyrakka - Drake Rider''s Stecktarge (Shield); wowhead npc=190485 Normal 423/8351 = 5.07%''Kyrakka - Backdraft Cleaver (Two-Hand); wowhead npc=190485 Normal 24/8351 = 0.29%''Kyrakka - Skyferno Rondel (One-Hand); wowhead npc=190485 Normal 52/8351 = 0.62%');

DELETE FROM `creature_loot_template` WHERE `ItemType`=0 AND (`Entry`, `Item`) IN ((188252, 193728), (188252, 193757), (188252, 193758), (188252, 193759), (188252, 193761), (189232, 193762), (189232, 193763), (189232, 193764), (189232, 193765), (189232, 193766), (189232, 193767), (199790, 193691), (199790, 193748), (199790, 193750), (199790, 193751), (199790, 193752), (199790, 193753), (199790, 193754), (199790, 193755), (199790, 193756));
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Chance`, `Comment`) VALUES
(188252, 0, 193728, 8.12, 'Melidrussa Chillworn - Scaleguard\'s Stalwart Greatboots (Feet); wowhead npc=188252 Normal 486/5986 = 8.12%'),
(188252, 0, 193757, 26.71, 'Melidrussa Chillworn - Ruby Whelp Shell (Trinket); wowhead npc=188252 Normal 1599/5986 = 26.71%'),
(188252, 0, 193758, 7.68, 'Melidrussa Chillworn - Subjugator\'s Chilling Grips (Hands); wowhead npc=188252 Normal 460/5986 = 7.68%'),
(188252, 0, 193759, 6.82, 'Melidrussa Chillworn - Egg Tender\'s Leggings (Legs); wowhead npc=188252 Normal 408/5986 = 6.82%'),
(188252, 0, 193761, 12.13, 'Melidrussa Chillworn - Chillworn\'s Infusion Staff (Two-Hand); wowhead npc=188252 Normal 726/5986 = 12.13%'),
(189232, 0, 193762, 7.63, 'Kokia Blazehoof - Blazebinder\'s Hoof (Trinket); wowhead npc=189232 Normal 438/5743 = 7.63%'),
(189232, 0, 193763, 28.42, 'Kokia Blazehoof - Fireproof Drape (Back); wowhead npc=189232 Normal 1632/5743 = 28.42%'),
(189232, 0, 193764, 6.62, 'Kokia Blazehoof - Invader\'s Firestorm Chestguard (Chest); wowhead npc=189232 Normal 380/5743 = 6.62%'),
(189232, 0, 193765, 6.83, 'Kokia Blazehoof - Blazebound Lieutenant\'s Helm (Head); wowhead npc=189232 Normal 392/5743 = 6.83%'),
(189232, 0, 193766, 11.04, 'Kokia Blazehoof - Kokia\'s Burnout Rod (Off-Hand); wowhead npc=189232 Normal 634/5743 = 11.04%'),
(189232, 0, 193767, 1.25, 'Kokia Blazehoof - Havoc Crusher (One-Hand); wowhead npc=189232 Normal 72/5743 = 1.25%'),
(199790, 0, 193691, 5.88, 'Kyrakka - Sky Saddle Cord (Waist); wowhead npc=190485 Normal 491/8351 = 5.88%'),
(199790, 0, 193748, 4.41, 'Kyrakka - Kyrakka\'s Searing Embers (Trinket); wowhead npc=190485 Normal 368/8351 = 4.41%'),
(199790, 0, 193750, 5.52, 'Kyrakka - Wind Soarer\'s Breeches (Legs); wowhead npc=190485 Normal 461/8351 = 5.52%'),
(199790, 0, 193751, 14.48, 'Kyrakka - Crown of Roaring Storms (Head); wowhead npc=190485 Normal 1209/8351 = 14.48%'),
(199790, 0, 193752, 10.83, 'Kyrakka - Galerattle Gauntlets (Hands); wowhead npc=190485 Normal 904/8351 = 10.83%'),
(199790, 0, 193753, 12.43, 'Kyrakka - Breastplate of Soaring Terror (Chest); wowhead npc=190485 Normal 1038/8351 = 12.43%'),
(199790, 0, 193754, 5.07, 'Kyrakka - Drake Rider\'s Stecktarge (Shield); wowhead npc=190485 Normal 423/8351 = 5.07%'),
(199790, 0, 193755, 0.29, 'Kyrakka - Backdraft Cleaver (Two-Hand); wowhead npc=190485 Normal 24/8351 = 0.29%'),
(199790, 0, 193756, 0.62, 'Kyrakka - Skyferno Rondel (One-Hand); wowhead npc=190485 Normal 52/8351 = 0.62%');
