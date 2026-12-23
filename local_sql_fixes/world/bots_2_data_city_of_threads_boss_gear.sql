-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_87_world_city_of_threads_boss_gear.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154 (d17/r14 + the user'' bosses next". The file
-- `2026_09_29_77_world_city_of_threads_boss_loot.sql` gave this map''s per-NPC encounter journal - the method the user approved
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
--     (`dev-tools/wowdb2 item <id>`, ItemSparse.Display): all 28 ids exist and their names
--     agree with wowhead''s section 2, this DB''s independent per-item counts (its
--   rates do not sum to one drop per kill), so a kill can legitimately yield no
--   gear; the per-boss sums are in each section comment.
-- A KILL''s `creature_template_difficulty.LootID`, which
-- `2026_09_29_77_world_city_of_threads_boss_loot.sql` sets to `Entry` on every difficulty row (0/1/2/23), so
-- the client''s four bosses
-- are registered encounters in this tree (`instance_azure_vault.cpp`); these
-- bosses are unported content (item 138), so a kill takes the ordinary
-- `Loot::FillLoot` path - one roll per row per kill, the item to one eligible
-- looter. Either way the Chance is the per-kill chance the party sees.
-- DELIBERATELY NOT IN THIS FILE
--   * The quest-item rows - already authored by `2026_09_29_77_world_city_of_threads_boss_loot.sql`.
--   * Trash loot and the zone-wide / map-wide pools (the 7x file''s).
--   * The junk / currency / quest-starter rows every one of these pages also
--     lists (quality 0 greys, `Timewarped Badge`, `Dragon Isles Supplies`,
--     `Story of a ... Victory`), and the quality-2 pre-season pieces some pages
--     carry with a Mythic-only count. Gear only: quality 3, class 2 (weapon) or
--     4 (armor) - the set the Azure Vault file authored.
--   * The items a page lists whose observed rate belongs to another boss of the
--     same dungeon (see the Normal-partition note):
--       - 216658 (Izo, the Grand Splicer) lists 28 and owns 8 (the other 20 are the map's other bosses' items)
--   * Izo''vizk and Nx and are
--     authored above.
--   * Vx 216649 (spawned, no client quest declaration; guide step 2 kills Nx and Vx
--     together): `npc=216649` has **no drop rows at all** (0 rows in its `drops`
--     listview), and the "Fangs of the Queen" encounter''vizk)
--     https://www.wowhead.com/npc=216648/normal-encounter-journal  (Nx)
--     https://www.wowhead.com/npc=216658/normal-encounter-journal  (Izo, the Grand Splicer)
-- ITEM LEVEL (roadmap item 155 - stated so the next reader is not misled):
-- drops arrive at the *template's* item level, not the receiver's (`Loot.cpp`
-- calls the static `Item::GetItemLevel(...)` with no `Player*` on this path).
-- This file changes no item id to fake that; the fix is item 155''s spawned bosses the loot id they are (the same guarded
--    UPDATE `2026_09_29_77_world_city_of_threads_boss_loot.sql` carries; on the live DB LootID is still 0 for these entries).
-- 2. The gear tables. `ItemType` 0 = item, `Chance` = percent (see the header),
--    `QuestRequired` 0, `LootMode` 1, `GroupId` 0 = independent rows, 1/1.
-- --- The Coaglamation (entry 216320, 7 items, 2058/4459 observed drops = 46.2%) ---
-- --- Orator Krix''Orator Krix''vizk - Oppressive Orator''s Larynx (Trinket); wowhead npc=216619 Normal 272/4887 = 5.57%''Orator Krix''vizk - Krix''vizk''s Speech Rod (Two-Hand); wowhead npc=216619 Normal 479/4887 = 9.8%''Orator Krix''vizk - Vociferous Subjugator''s Bracers (Wrist); wowhead npc=216619 Normal 325/4887 = 6.65%''Orator Krix''vizk - Cinch of Lingering Influence (Waist); wowhead npc=216619 Normal 342/4887 = 7.0%''Orator Krix''vizk - Whisperer''s Echoing Steps (Feet); wowhead npc=216619 Normal 483/4887 = 9.88%''Orator Krix''vizk - Subduer''s Terrorgrips (Hands); wowhead npc=216619 Normal 227/4887 = 4.64%''Nx - Twin Fang Instruments (Trinket); wowhead npc=216648 Normal 236/5065 = 4.66%''Nx - Kingslayer''s Frostfang (One-Hand); wowhead npc=216648 Normal 347/5065 = 6.85%''Nx - Pail of Preserved Obscurity (Off-Hand); wowhead npc=216648 Normal 299/5065 = 5.9%''Nx - Legplates of Duality (Legs); wowhead npc=216648 Normal 634/5065 = 12.52%''Nx - Penumbral Rimeguards (Wrist); wowhead npc=216648 Normal 232/5065 = 4.58%''Nx - Shadowchill Amice (Shoulder); wowhead npc=216648 Normal 330/5065 = 6.52%''Nx - Arachnofrost Vest (Chest); wowhead npc=216648 Normal 171/5065 = 3.38%''Izo, the Grand Splicer - Cirral Concoctory (Trinket); wowhead npc=216658 Normal 598/6130 = 9.76%''Izo, the Grand Splicer - Splice ''n Dice (One-Hand); wowhead npc=216658 Normal 47/6130 = 0.77%''Izo, the Grand Splicer - Surgical Heartstopper (Two-Hand); wowhead npc=216658 Normal 262/6130 = 4.27%''Izo, the Grand Splicer - Flesh Connector''s Epaulets (Shoulder); wowhead npc=216658 Normal 404/6130 = 6.59%''Izo, the Grand Splicer - Entwined Chimeric Legguards (Legs); wowhead npc=216658 Normal 393/6130 = 6.41%''Izo, the Grand Splicer - Intertwiner''s Shadowcowl (Head); wowhead npc=216658 Normal 337/6130 = 5.5%''Izo, the Grand Splicer - Viscera-Lathered Coat (Chest); wowhead npc=216658 Normal 444/6130 = 7.24%''Izo, the Grand Splicer - Experiment 08752''s Band (Finger); wowhead npc=216658 Normal 1488/6130 = 24.27%');

DELETE FROM `creature_loot_template` WHERE `ItemType`=0 AND (`Entry`, `Item`) IN ((216320, 219320), (216320, 221177), (216320, 221178), (216320, 221179), (216320, 221180), (216320, 221181), (216320, 221182), (216619, 219318), (216619, 221166), (216619, 221167), (216619, 221168), (216619, 221169), (216619, 221170), (216648, 219319), (216648, 221171), (216648, 221172), (216648, 221173), (216648, 221174), (216648, 221175), (216648, 221176), (216658, 219321), (216658, 221183), (216658, 221184), (216658, 221185), (216658, 221186), (216658, 221187), (216658, 221188), (216658, 221189));
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Chance`, `Comment`) VALUES
(216320, 0, 219320, 2.38, 'The Coaglamation - Viscous Coaglam (Trinket); wowhead npc=216320 Normal 106/4459 = 2.38%'),
(216320, 0, 221177, 2.24, 'The Coaglamation - Old-Blood Hielaman (Shield); wowhead npc=216320 Normal 100/4459 = 2.24%'),
(216320, 0, 221178, 5.58, 'The Coaglamation - Ichor-Stained Sollerets (Feet); wowhead npc=216320 Normal 249/4459 = 5.58%'),
(216320, 0, 221179, 4.55, 'The Coaglamation - Coagulum Cuirass (Chest); wowhead npc=216320 Normal 203/4459 = 4.55%'),
(216320, 0, 221180, 5.92, 'The Coaglamation - Gorebound Stranglers (Hands); wowhead npc=216320 Normal 264/4459 = 5.92%'),
(216320, 0, 221181, 20.65, 'The Coaglamation - Elder\'s Hemolymphal Periapt (Neck); wowhead npc=216320 Normal 921/4459 = 20.65%'),
(216320, 0, 221182, 4.82, 'The Coaglamation - Vitriolic Veinwoven Wraps (Wrist); wowhead npc=216320 Normal 215/4459 = 4.82%'),
(216619, 0, 219318, 5.57, 'Orator Krix\'vizk - Oppressive Orator\'s Larynx (Trinket); wowhead npc=216619 Normal 272/4887 = 5.57%'),
(216619, 0, 221166, 9.8, 'Orator Krix\'vizk - Krix\'vizk\'s Speech Rod (Two-Hand); wowhead npc=216619 Normal 479/4887 = 9.8%'),
(216619, 0, 221167, 6.65, 'Orator Krix\'vizk - Vociferous Subjugator\'s Bracers (Wrist); wowhead npc=216619 Normal 325/4887 = 6.65%'),
(216619, 0, 221168, 7, 'Orator Krix\'vizk - Cinch of Lingering Influence (Waist); wowhead npc=216619 Normal 342/4887 = 7.0%'),
(216619, 0, 221169, 9.88, 'Orator Krix\'vizk - Whisperer\'s Echoing Steps (Feet); wowhead npc=216619 Normal 483/4887 = 9.88%'),
(216619, 0, 221170, 4.64, 'Orator Krix\'vizk - Subduer\'s Terrorgrips (Hands); wowhead npc=216619 Normal 227/4887 = 4.64%'),
(216648, 0, 219319, 4.66, 'Nx - Twin Fang Instruments (Trinket); wowhead npc=216648 Normal 236/5065 = 4.66%'),
(216648, 0, 221171, 6.85, 'Nx - Kingslayer\'s Frostfang (One-Hand); wowhead npc=216648 Normal 347/5065 = 6.85%'),
(216648, 0, 221172, 5.9, 'Nx - Pail of Preserved Obscurity (Off-Hand); wowhead npc=216648 Normal 299/5065 = 5.9%'),
(216648, 0, 221173, 12.52, 'Nx - Legplates of Duality (Legs); wowhead npc=216648 Normal 634/5065 = 12.52%'),
(216648, 0, 221174, 4.58, 'Nx - Penumbral Rimeguards (Wrist); wowhead npc=216648 Normal 232/5065 = 4.58%'),
(216648, 0, 221175, 6.52, 'Nx - Shadowchill Amice (Shoulder); wowhead npc=216648 Normal 330/5065 = 6.52%'),
(216648, 0, 221176, 3.38, 'Nx - Arachnofrost Vest (Chest); wowhead npc=216648 Normal 171/5065 = 3.38%'),
(216658, 0, 219321, 9.76, 'Izo, the Grand Splicer - Cirral Concoctory (Trinket); wowhead npc=216658 Normal 598/6130 = 9.76%'),
(216658, 0, 221183, 0.77, 'Izo, the Grand Splicer - Splice \'n Dice (One-Hand); wowhead npc=216658 Normal 47/6130 = 0.77%'),
(216658, 0, 221184, 4.27, 'Izo, the Grand Splicer - Surgical Heartstopper (Two-Hand); wowhead npc=216658 Normal 262/6130 = 4.27%'),
(216658, 0, 221185, 6.59, 'Izo, the Grand Splicer - Flesh Connector\'s Epaulets (Shoulder); wowhead npc=216658 Normal 404/6130 = 6.59%'),
(216658, 0, 221186, 6.41, 'Izo, the Grand Splicer - Entwined Chimeric Legguards (Legs); wowhead npc=216658 Normal 393/6130 = 6.41%'),
(216658, 0, 221187, 5.5, 'Izo, the Grand Splicer - Intertwiner\'s Shadowcowl (Head); wowhead npc=216658 Normal 337/6130 = 5.5%'),
(216658, 0, 221188, 7.24, 'Izo, the Grand Splicer - Viscera-Lathered Coat (Chest); wowhead npc=216658 Normal 444/6130 = 7.24%'),
(216658, 0, 221189, 24.27, 'Izo, the Grand Splicer - Experiment 08752\'s Band (Finger); wowhead npc=216658 Normal 1488/6130 = 24.27%');
