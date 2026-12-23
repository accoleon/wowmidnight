-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_85_world_ara_kara_city_of_echoes_boss_gear.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154 (d17/r14 + the user'' bosses next". The file
-- `2026_09_29_75_world_ara_kara_city_of_echoes_boss_loot.sql` gave this map''s per-NPC encounter journal - the method the user approved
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
--     (`dev-tools/wowdb2 item <id>`, ItemSparse.Display): all 15 ids exist and their names
--     agree with wowhead''s section 2, this DB''s independent per-item counts (its
--   rates do not sum to one drop per kill), so a kill can legitimately yield no
--   gear; the per-boss sums are in each section comment.
-- A KILL''s `creature_template_difficulty.LootID`, which
-- `2026_09_29_75_world_ara_kara_city_of_echoes_boss_loot.sql` sets to `Entry` on every difficulty row (0/1/2/23), so
-- the client''s four bosses
-- are registered encounters in this tree (`instance_azure_vault.cpp`); these
-- bosses are unported content (item 138), so a kill takes the ordinary
-- `Loot::FillLoot` path - one roll per row per kill, the item to one eligible
-- looter. Either way the Chance is the per-kill chance the party sees.
-- DELIBERATELY NOT IN THIS FILE
--   * The quest-item rows - already authored by `2026_09_29_75_world_ara_kara_city_of_echoes_boss_loot.sql`.
--   * Trash loot and the zone-wide / map-wide pools (the 7x file''s).
--   * The junk / currency / quest-starter rows every one of these pages also
--     lists (quality 0 greys, `Timewarped Badge`, `Dragon Isles Supplies`,
--     `Story of a ... Victory`), and the quality-2 pre-season pieces some pages
--     carry with a Mythic-only count. Gear only: quality 3, class 2 (weapon) or
--     4 (armor) - the set the Azure Vault file authored.
--   * The items a page lists whose observed rate belongs to another boss of the
--     same dungeon (see the Normal-partition note):
--       - 215407 (Ki'katal the Harvester) lists 19 and owns 8 (the other 11 are the map's other bosses''katal''zekt and are authored above.
--   * Avanoxx 213179: no `creature` spawn (75 file's decision row). Rasha'nan 224552
--     (spawned twice on this map by an anomaly; its encounter is map 2662''s scope.
-- SOURCE PAGES USED IN THIS FILE
--     https://www.wowhead.com/npc=215405/normal-encounter-journal  (Anub''katal the Harvester)
-- ITEM LEVEL (roadmap item 155 - stated so the next reader is not misled):
-- drops arrive at the *template's* item level, not the receiver's (`Loot.cpp`
-- calls the static `Item::GetItemLevel(...)` with no `Player*` on this path).
-- This file changes no item id to fake that; the fix is item 155''s spawned bosses the loot id they are (the same guarded
--    UPDATE `2026_09_29_75_world_ara_kara_city_of_echoes_boss_loot.sql` carries; on the live DB LootID is still 0 for these entries).
-- 2. The gear tables. `ItemType` 0 = item, `Chance` = percent (see the header),
--    `QuestRequired` 0, `LootMode` 1, `GroupId` 0 = independent rows, 1/1.
-- --- Anub''Anub''zekt - Refracting Aggression Module (Trinket); wowhead npc=215405 Normal 31/5412 = 0.57%''Anub''zekt - Ceaseless Swarmgland (Trinket); wowhead npc=215405 Normal 187/5412 = 3.46%''Anub''zekt - Swarmcaller''s Shroud (Back); wowhead npc=215405 Normal 1631/5412 = 30.14%''Anub''zekt - Swarm Monarch''s Spaulders (Shoulder); wowhead npc=215405 Normal 436/5412 = 8.06%''Anub''zekt - Cryptbound Headpiece (Head); wowhead npc=215405 Normal 361/5412 = 6.67%''Anub''zekt - Unbreakable Beetlebane Bindings (Wrist); wowhead npc=215405 Normal 412/5412 = 7.61%''Anub''zekt - Burrower''s Cinch (Waist); wowhead npc=215405 Normal 351/5412 = 6.49%''katal the Harvester (entry 215407, 8 items, 9021/11351 observed drops = 79.5%) ---

DELETE FROM `creature_loot_template` WHERE `ItemType`=0 AND (`Entry`, `Item`) IN ((215405, 219315), (215405, 219316), (215405, 221154), (215405, 221155), (215405, 221156), (215405, 221157), (215405, 221158), (215407, 219317), (215407, 221159), (215407, 221160), (215407, 221161), (215407, 221162), (215407, 221163), (215407, 221164), (215407, 221165));
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Chance`, `Comment`) VALUES
(215405, 0, 219315, 0.57, 'Anub\'zekt - Refracting Aggression Module (Trinket); wowhead npc=215405 Normal 31/5412 = 0.57%'),
(215405, 0, 219316, 3.46, 'Anub\'zekt - Ceaseless Swarmgland (Trinket); wowhead npc=215405 Normal 187/5412 = 3.46%'),
(215405, 0, 221154, 30.14, 'Anub\'zekt - Swarmcaller\'s Shroud (Back); wowhead npc=215405 Normal 1631/5412 = 30.14%'),
(215405, 0, 221155, 8.06, 'Anub\'zekt - Swarm Monarch\'s Spaulders (Shoulder); wowhead npc=215405 Normal 436/5412 = 8.06%'),
(215405, 0, 221156, 6.67, 'Anub\'zekt - Cryptbound Headpiece (Head); wowhead npc=215405 Normal 361/5412 = 6.67%'),
(215405, 0, 221157, 7.61, 'Anub\'zekt - Unbreakable Beetlebane Bindings (Wrist); wowhead npc=215405 Normal 412/5412 = 7.61%'),
(215405, 0, 221158, 6.49, 'Anub\'zekt - Burrower\'s Cinch (Waist); wowhead npc=215405 Normal 351/5412 = 6.49%'),
(215407, 0, 219317, 21.28, 'Ki\'katal the Harvester - Harvester\'s Edict (Trinket); wowhead npc=215407 Normal 2416/11351 = 21.28%'),
(215407, 0, 221159, 2.69, 'Ki\'katal the Harvester - Harvester\'s Interdiction (Two-Hand); wowhead npc=215407 Normal 305/11351 = 2.69%'),
(215407, 0, 221160, 1.37, 'Ki\'katal the Harvester - Blight Hunter\'s Scalpelglaive (One-Hand); wowhead npc=215407 Normal 156/11351 = 1.37%'),
(215407, 0, 221161, 20.54, 'Ki\'katal the Harvester - Experimental Goresilk Chestguard (Chest); wowhead npc=215407 Normal 2332/11351 = 20.54%'),
(215407, 0, 221162, 7.61, 'Ki\'katal the Harvester - Claws of Tainted Ichor (Hands); wowhead npc=215407 Normal 864/11351 = 7.61%'),
(215407, 0, 221163, 7.52, 'Ki\'katal the Harvester - Whispering Mask (Head); wowhead npc=215407 Normal 854/11351 = 7.52%'),
(215407, 0, 221164, 6.24, 'Ki\'katal the Harvester - Archaic Venomancer\'s Legwraps (Legs); wowhead npc=215407 Normal 708/11351 = 6.24%'),
(215407, 0, 221165, 12.21, 'Ki\'katal the Harvester - Unceremonious Bloodletter (One-Hand); wowhead npc=215407 Normal 1386/11351 = 12.21%');
