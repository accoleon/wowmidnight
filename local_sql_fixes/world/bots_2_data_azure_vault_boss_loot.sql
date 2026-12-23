-- The Azure Vault (map 2515): the dungeon awards no loot at all; populate the
-- four boss tables from the sources.
-- (user-reported: "Killing Leymor didn't award us any items,
-- so check if the loot tables for the dungeon are populated.").
-- THE DEFECT
-- map-2515 creature entries 44
--... with a non-zero LootID (creature_template_difficulty) 0
-- creature_loot_template rows reachable from those LootIDs 0
-- --- world-wide for contrast ---
-- creature_loot_template rows 311,211
-- creature_template_difficulty rows with LootID <> 0 12,039
-- So the loot system works everywhere else; The Azure Vault has no loot data.
-- IS IT ONE DUNGEON OR A WHOLE CLASS? It is the class. Spawned creature entries
-- per map, how many carry a non-zero LootID, and how many creature_loot_template
-- rows those LootIDs have:
-- map dungeon entries with LootID c_l_t rows
-- 2515 The Azure Vault 44 0 0 <- the control
-- 2521 Ruby Life Pools 50 0 0
-- 2648 The Rookery 28 0 0
-- 2649 Priory of the Sacred Flame 47 0 0
-- 2651 Darkflame Cleft 54 0 0
-- 2652 The Stonevault 34 0 0
-- 2660 Ara-Kara, City of Echoes 38 0 0
-- 2661 Cinderbrew Meadery 39 0 0
-- 2662 The Dawnbreaker 12 0 0
-- 2669 City of Threads 106 0 0
-- 2830 Eco-Dome Al'dani 34 0 0
-- (2830 is Midnight's Eco-Dome Al'dani - every one is zero; Magisters' Terrace,
-- 2811, has no spawns in this DB at all, so it is not in the sample. World-wide only 101 of the
-- DB's maps have any lootable spawn at all, and they are the legacy ones -
-- Northrend 571 (1026 entries), Outland 530 (1024), Kalimdor 1 (987), Eastern
-- Kingdoms 0 (977), and so on down to the classic raids. Above map 2000 only
-- 2175 (12 entries) and 2552 (3 entries) carry any LootID. So the DF/Midnight
-- dungeon loot tables were never imported: this file is the first slice of a
-- content project, not a one-off fix, and the other ten maps above are the
-- same job with the same sources.)
-- HOW LOOT REACHES A KILL ON THIS BRANCH
-- * `LootID` is not on `creature_template` here; `Creature::GetLootId()`
-- (Creature.cpp:1354-1359) returns the *current difficulty's*
-- `creature_template_difficulty.LootID`. These entries have four rows each
-- (difficulty 0/1/2/23) and the client's fallback chain reaches them from
-- every difficulty this map can run: Difficulty.db2 8 (Mythic Keystone) ->
-- 23 (Mythic) -> 2 (Heroic) -> 1 (Normal), and 24 (Timewalking, the variant
-- `LFGDungeons` 3148 queues for) -> 2. The UPDATE below therefore writes
-- every row of the entry, so all of them - Normal, Heroic, Mythic, the
-- Keystone chain and Timewalking - read the loot id this file sets.
-- * A *boss* kill takes the personal-loot path: `instance_azure_vault`
-- registers encounters 2582 (Leymor), 2583 (Telash), 2584 (Umbrelskul),
-- 2585 (Azureblade) (instance_azure_vault.cpp `encounters[]`), so
-- `Unit::Kill` calls `GenerateDungeonEncounterPersonalLoot(...)` with the
-- creature's loot id (Unit.cpp:11366) -> `LootTemplate::ProcessPersonalLoot`
-- (LootMgr.cpp:698-818). Trash takes `Loot::FillLoot` (Unit.cpp:11384).
-- * Both paths roll a non-grouped row **once per kill** and, on a hit, hand
-- the item to one eligible looter, so the `Chance` below is the per-kill
-- chance the whole party sees, exactly as the source measured it.
-- THE SOURCE OF EVERY NUMBER BELOW
-- * Item *sets* per boss: the user's guide,
-- https://www.icy-veins.com/wow/the-azure-vault-dungeon-guide (section 7,
-- "The Azure Vault Loot Table") - it names the items but states no rates.
-- * Rates: wowhead's per-NPC encounter-journal page for that boss, difficulty
-- Normal - "N out of M kills", the count and the denominator are quoted in
-- each row's Comment, the percentage is N/M rounded to 2 decimals:
-- https://www.wowhead.com/npc=186644/leymor/normal-encounter-journal
-- https://www.wowhead.com/npc=186739/azureblade/normal-encounter-journal
-- https://www.wowhead.com/npc=186737/telash-greywing/normal-encounter-journal
-- https://www.wowhead.com/npc=186738/umbrelskul/normal-encounter-journal
-- These are wowhead's *observed* client-side rates, not a Blizzard file;
-- they are the numbers the user pointed at, and no rate here is invented.
-- * The quest-item rows (section 3) are the client's own declaration, not a
-- guess: `world.creature_questitem` (imported from the client's Creature.db2
-- list) names the item for the entry, `world.quest_objectives` (Type 1) names
-- the quest that requires it and how many, and the same wowhead pages give
-- the observed rate. `quest_template` carries all seven quests

DELETE FROM `creature_loot_template` WHERE `Entry` IN (186644, 186737, 186738, 186739);
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `Comment`) VALUES
(186644, 0, 193633, 21.11, 0, 'Leymor - Unstable Arcane Loop (Finger); wowhead npc=186644 Normal 1108/5249 = 21.11%'),
(186644, 0, 193634, 3.73, 0, 'Leymor - Burgeoning Seed (Trinket); wowhead npc=186644 Normal 196/5249 = 3.73%'),
(186644, 0, 193635, 5.16, 0, 'Leymor - Infused Elemental Bands (Wrist); wowhead npc=186644 Normal 271/5249 = 5.16%'),
(186644, 0, 193636, 6.31, 0, 'Leymor - Cinch of Forgotten Duty (Waist); wowhead npc=186644 Normal 331/5249 = 6.31%'),
(186644, 0, 193637, 6.27, 0, 'Leymor - Spaulders of Wild Growth (Shoulder); wowhead npc=186644 Normal 329/5249 = 6.27%'),
(186644, 0, 193638, 3.14, 0, 'Leymor - Ley-Line Tracer (Two-Hand); wowhead npc=186644 Normal 165/5249 = 3.14%'),
(186644, 0, 194449, 0.02, 1, 'Giant Core x5 quest 66950; creature_questitem 186644; wowhead npc=186644 Normal 1/5249 = 0.02%'),
(186737, 0, 192126, 0.24, 1, 'Intact Dracthyr Weapon x25 quest 66517; creature_questitem 186737; wowhead npc=186737 Normal 10/4164 = 0.24%'),
(186737, 0, 193647, 38.3, 0, 'Telash Greywing - Custodian\'s Medallion of Delusion (Neck); wowhead npc=186737 Normal 1595/4164 = 38.3%'),
(186737, 0, 193648, 6.8, 0, 'Telash Greywing - Azureblade\'s Work Gloves (Hands); wowhead npc=186737 Normal 283/4164 = 6.8%'),
(186737, 0, 193649, 7.56, 0, 'Telash Greywing - Mirage Bindings (Wrist); wowhead npc=186737 Normal 315/4164 = 7.56%'),
(186737, 0, 193650, 7.83, 0, 'Telash Greywing - Illusion Breaker\'s Waistguard (Waist); wowhead npc=186737 Normal 326/4164 = 7.83%'),
(186737, 0, 193651, 2.45, 0, 'Telash Greywing - Golden-Winged Rod (Two-Hand); wowhead npc=186737 Normal 102/4164 = 2.45%'),
(186738, 0, 193403, 5.12, 1, 'Crystalline Focus x1 quest 66865; creature_questitem 186738; wowhead npc=186738 Normal 210/4099 = 5.12%'),
(186738, 0, 193415, 4.03, 1, 'Sindragosa\'s Records x1 quest 66873; creature_questitem 186738; wowhead npc=186738 Normal 165/4099 = 4.03%'),
(186738, 0, 193639, 3.12, 0, 'Umbrelskul - Umbrelskul\'s Fractured Heart (Trinket); wowhead npc=186738 Normal 128/4099 = 3.12%'),
(186738, 0, 193641, 5.81, 0, 'Umbrelskul - Headwrap of the Abandoned (Head); wowhead npc=186738 Normal 238/4099 = 5.81%'),
(186738, 0, 193642, 11.83, 0, 'Umbrelskul - Mantle of Yearned Freedom (Shoulder); wowhead npc=186738 Normal 485/4099 = 11.83%'),
(186738, 0, 193643, 7.95, 0, 'Umbrelskul - Stasis-Freed Leggings (Legs); wowhead npc=186738 Normal 326/4099 = 7.95%'),
(186738, 0, 193644, 13.34, 0, 'Umbrelskul - Cuirass of Irreparable Madness (Chest); wowhead npc=186738 Normal 547/4099 = 13.34%'),
(186738, 0, 193645, 4.51, 0, 'Umbrelskul - Crystalized Bulwark (Shield); wowhead npc=186738 Normal 185/4099 = 4.51%'),
(186738, 0, 193646, 3.46, 0, 'Umbrelskul - Refraction\'s Edge (One-Hand); wowhead npc=186738 Normal 142/4099 = 3.46%'),
(186738, 0, 198514, 5.22, 1, 'The Sealed Vault x1 quest 70170; creature_questitem 186738; wowhead npc=186738 Normal 214/4099 = 5.22%'),
(186738, 0, 199822, 0.29, 1, 'Impressive Dragon Skull x5 quest 70779; creature_questitem 186738; wowhead npc=186738 Normal 12/4099 = 0.29%'),
(186738, 0, 202002, 0.02, 1, 'Enlightened Renascence x4 quest 72528; creature_questitem 186738; wowhead npc=186738 Normal 1/4099 = 0.02%'),
(186738, 0, 212684, 1.49, 0, 'Umbrelskul - Umbrelskul\'s Fractured Heart (Trinket); wowhead npc=186738 Normal 61/4099 = 1.49%'),
(186739, 0, 193628, 8.06, 0, 'Azureblade - Tome of Unstable Power (Trinket); wowhead npc=186739 Normal 283/3511 = 8.06%'),
(186739, 0, 193629, 40.64, 0, 'Azureblade - Cloak of Lost Devotion (Back); wowhead npc=186739 Normal 1427/3511 = 40.64%'),
(186739, 0, 193630, 8.23, 0, 'Azureblade - Twenty-Two-League Striders (Feet); wowhead npc=186739 Normal 289/3511 = 8.23%'),
(186739, 0, 193631, 4.1, 0, 'Azureblade - Horizon Splitter (One-Hand); wowhead npc=186739 Normal 144/3511 = 4.1%'),
(186739, 0, 193632, 4.93, 0, 'Azureblade - Tz\'onna, Fear-Striker (One-Hand); wowhead npc=186739 Normal 173/3511 = 4.93%'),
(186739, 0, 212685, 3.82, 0, 'Azureblade - Tome of Unstable Power (Trinket); wowhead npc=186739 Normal 134/3511 = 3.82%');

DELETE FROM `creature_template_difficulty` WHERE `Entry` IN (186644, 186737, 186738, 186739);
INSERT INTO `creature_template_difficulty` (`Entry`, `DifficultyID`, `LevelScalingDeltaMin`, `LevelScalingDeltaMax`, `ContentTuningID`, `HealthScalingExpansion`, `HealthModifier`, `CreatureDifficultyID`, `TypeFlags`, `TypeFlags2`, `LootID`, `VerifiedBuild`) VALUES
(186644, 0, 0, 0, 0, 0, 35, 210969, 2097224, 128, 186644, 0),
(186644, 1, 2, 2, 2939, 9, 35, 277144, 2097224, 128, 186644, 47187),
(186644, 2, 0, 0, 0, 9, 35, 277145, 2097224, 128, 186644, 0),
(186644, 23, 2, 2, 2157, 9, 35, 210969, 2097224, 128, 186644, 46658),
(186737, 0, 0, 0, 0, 0, 31.5, 211138, 2097224, 128, 186737, 0),
(186737, 1, 2, 2, 2939, 9, 31.5, 211138, 2097224, 128, 186737, 47187),
(186737, 2, 2, 2, 2156, 9, 31.5, 211138, 2097224, 128, 186737, 47187),
(186737, 23, 2, 2, 2157, 9, 31.5, 211138, 2097224, 128, 186737, 46879),
(186738, 0, 0, 0, 0, 0, 35.7, 211139, 2097224, 129, 186738, 0),
(186738, 1, 2, 2, 2939, 9, 35.7, 211139, 2097224, 129, 186738, 47187),
(186738, 2, 2, 2, 2156, 9, 35.7, 211139, 2097224, 129, 186738, 47187),
(186738, 23, 2, 2, 2157, 9, 35.7, 224899, 2097224, 129, 186738, 46879),
(186739, 0, 0, 0, 0, 0, 25, 211140, 2097224, 67108992, 186739, 0),
(186739, 1, 2, 2, 2939, 9, 25, 211140, 2097224, 67108992, 186739, 47187),
(186739, 2, 2, 2, 2156, 9, 25, 211140, 2097224, 67108992, 186739, 47187),
(186739, 23, 2, 2, 2157, 9, 25, 211140, 2097224, 67108992, 186739, 46879);
