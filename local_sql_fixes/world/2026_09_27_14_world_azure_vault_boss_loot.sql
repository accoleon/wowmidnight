-- ---------------------------------------------------------------------------
-- The Azure Vault (map 2515): the dungeon awards no loot at all; populate the
-- four boss tables from the sources.
-- Roadmap item 154 (user-reported: "Killing Leymor didn't award us any items,
-- so check if the loot tables for the dungeon are populated.").
--
-- THE DEFECT (measured read-only on the live world DB, 2026-09-27)
--   map-2515 creature entries                                  44
--   ... with a non-zero LootID (creature_template_difficulty)    0
--   creature_loot_template rows reachable from those LootIDs     0
--   --- world-wide for contrast ---
--   creature_loot_template rows                            311,211
--   creature_template_difficulty rows with LootID <> 0       12,039
-- So the loot system works everywhere else; The Azure Vault has no loot data.
--
-- IS IT ONE DUNGEON OR A WHOLE CLASS? It is the class. Spawned creature entries
-- per map, how many carry a non-zero LootID, and how many creature_loot_template
-- rows those LootIDs have (same read-only query, 2026-09-27):
--
--   map   dungeon                entries  with LootID  c_l_t rows
--   2515  The Azure Vault             44        0            0     <- the control
--   2521  Ruby Life Pools             50        0            0
--   2648  The Rookery                 28        0            0
--   2649  Priory of the Sacred Flame  47        0            0
--   2651  Darkflame Cleft             54        0            0
--   2652  The Stonevault              34        0            0
--   2660  Ara-Kara, City of Echoes    38        0            0
--   2661  Cinderbrew Meadery          39        0            0
--   2662  The Dawnbreaker            12        0            0
--   2669  City of Threads           106        0            0
--   2830  Eco-Dome Al'dani            34        0            0
--
-- (2830 is Midnight's Eco-Dome Al'dani - every one is zero; Magisters' Terrace,
-- 2811, has no spawns in this DB at all, so it is not in the sample. World-wide only 101 of the
-- DB's maps have any lootable spawn at all, and they are the legacy ones -
-- Northrend 571 (1026 entries), Outland 530 (1024), Kalimdor 1 (987), Eastern
-- Kingdoms 0 (977), and so on down to the classic raids. Above map 2000 only
-- 2175 (12 entries) and 2552 (3 entries) carry any LootID. So the DF/Midnight
-- dungeon loot tables were never imported: this file is the first slice of a
-- content project, not a one-off fix, and the other ten maps above are the
-- same job with the same sources.)
--
-- HOW LOOT REACHES A KILL ON THIS BRANCH
--   * `LootID` is not on `creature_template` here; `Creature::GetLootId()`
--     (Creature.cpp:1354-1359) returns the *current difficulty's*
--     `creature_template_difficulty.LootID`. These entries have four rows each
--     (difficulty 0/1/2/23) and the client's fallback chain reaches them from
--     every difficulty this map can run: Difficulty.db2 8 (Mythic Keystone) ->
--     23 (Mythic) -> 2 (Heroic) -> 1 (Normal), and 24 (Timewalking, the variant
--     `LFGDungeons` 3148 queues for) -> 2. The UPDATE below therefore writes
--     every row of the entry, so all of them - Normal, Heroic, Mythic, the
--     Keystone chain and Timewalking - read the loot id this file sets.
--   * A *boss* kill takes the personal-loot path: `instance_azure_vault`
--     registers encounters 2582 (Leymor), 2583 (Telash), 2584 (Umbrelskul),
--     2585 (Azureblade) (instance_azure_vault.cpp `encounters[]`), so
--     `Unit::Kill` calls `GenerateDungeonEncounterPersonalLoot(...)` with the
--     creature's loot id (Unit.cpp:11366) -> `LootTemplate::ProcessPersonalLoot`
--     (LootMgr.cpp:698-818). Trash takes `Loot::FillLoot` (Unit.cpp:11384).
--   * Both paths roll a non-grouped row **once per kill** and, on a hit, hand
--     the item to one eligible looter, so the `Chance` below is the per-kill
--     chance the whole party sees, exactly as the source measured it.
--
-- THE SOURCE OF EVERY NUMBER BELOW
--   * Item *sets* per boss: the user's guide,
--     https://www.icy-veins.com/wow/the-azure-vault-dungeon-guide (section 7,
--     "The Azure Vault Loot Table") - it names the items but states no rates.
--   * Rates: wowhead's per-NPC encounter-journal page for that boss, difficulty
--     Normal - "N out of M kills", the count and the denominator are quoted in
--     each row's Comment, the percentage is N/M rounded to 2 decimals:
--       https://www.wowhead.com/npc=186644/leymor/normal-encounter-journal
--       https://www.wowhead.com/npc=186739/azureblade/normal-encounter-journal
--       https://www.wowhead.com/npc=186737/telash-greywing/normal-encounter-journal
--       https://www.wowhead.com/npc=186738/umbrelskul/normal-encounter-journal
--     These are wowhead's *observed* client-side rates, not a Blizzard file;
--     they are the numbers the user pointed at, and no rate here is invented.
--   * The quest-item rows (section 3) are the client's own declaration, not a
--     guess: `world.creature_questitem` (imported from the client's Creature.db2
--     list) names the item for the entry, `world.quest_objectives` (Type 1) names
--     the quest that requires it and how many, and the same wowhead pages give
--     the observed rate. `quest_template` carries all seven quests
--     (66517/66865/66873/66950/70170/70779/72528).
--   * Every item id was resolved against the client DB2 by *name*
--     (`dev-tools/wowdb2`, ItemSparse.Display -> id, then Item.db2 for
--     class/subclass/inventory), and independently cross-checked against the
--     item ids the wowhead pages link. The two agree for all 23 items.
--
-- WHAT THE RATES MEAN, AND WHAT A KILL CAN LOOK LIKE (read this before
-- reporting "still no loot"): the six Leymor rows sum to 45.7%, Azureblade
-- 69.8%, Telash 62.9%, Umbrelskul 51.5% - so a kill can legitimately yield
-- nothing, and the source's own counts say the same thing (1108 gear drops out
-- of 5249 Leymor kills, for the ring alone). The rows are independent
-- (GroupId 0) because that is the shape the observed counts have; forcing one
-- item per kill would mean inventing rates, which this file does not do.
--
-- NOT IN THIS FILE, DELIBERATELY
--   * The grey junk / fishing / zone-wide rows the same wowhead pages list, with
--     their own observed rates (`Broken Branch` 192747 1702/5249 = 32.4%,
--     `Giant Stone Eye` 192654 927/5249 = 17.7%, `Giant's Heart` 192702 83/5249,
--     `Dragon Tooth` 192613 746/4099, `Curio of Yore` 192746 318/4099,
--     `Nearly Unbreakable Horn` 192710, `Storm Spirit` 220737, `Story of a
--     Spectacular/memorable Victory` 201471/201470, `Draconic Glamour` 198972,
--     `Titan Training Matrix II` 198056, the Wildercraft reagents 193050/193922
--     and the fifty-odd 1887xx/199xxx quest-reward greens older guides list for
--     these NPCs). The guide's boss tables list only the gear this file adds,
--     and the junk/fishing rows are zone-wide pools rather than boss loot.
--     `Storm Spirit` (220737) is called out separately below - the client
--     declares it on *every* creature of the map, so it is a trash-loot
--     decision, not a boss one.
--   * Trash loot, including the client-declared quest items of the 40 non-boss
--     entries. `creature_questitem` names three of them (201835 Tarasek Looter,
--     201829 Nullmagic Hornswog, and 220737 on all 44), but those carriers have
--     `LootID = 0`, which item 120's file recorded as the wider "B-pair"
--     problem it deliberately did not take on; this file only assigns the four
--     bosses. See the last section for what that leaves.
--   * Trash loot. The guide has no per-mob loot table and wowhead's per-trash
--     pages carry the same zone-wide pool, not a mob-specific one, so there is
--     nothing to cite: the 40 non-boss entries stay at LootID 0 on purpose.
--   * Azureblade (186739) and Umbrelskul (186738) have no `ScriptName` in this
--     tree (unported content, item 138), so their tables can be inspected only
--     by a GM kill; their loot data is added anyway because it is the same
--     defect and the same source.
--
-- ITEM LEVEL (roadmap item 155 - stated here so the next reader is not misled)
--   Drops currently arrive at the **template's** item level, not the
--   receiver's: `Loot.cpp:642` and `:664` call the static
--   `Item::GetItemLevel(itemTemplate, bonusData, bonusData.RequiredLevel, 0,
--   ...)` with no `Player*`, so nothing resolves the content tuning of whoever
--   gets the item (`Item::GetItemLevel(Player const*)` exists, Item.h:353, and
--   is not used on this path). This file changes no item id to fake that - the
--   fix is item 155's. The 25 items are all ilvl 250 / quality 3 / ExpansionID 9
--   with `ContentTuningID = 0` in Item.db2 *and* ItemSparse.db2, so nothing in
--   their item row scales them by viewer either. [INFERENCE] the item *bonus*
--   data (ItemBonusMgr) was not read for this file, so a contextual bonus that
--   carries a ContentTuningID cannot be ruled out from here.
--
-- IDEMPOTENT. The LootID UPDATE is a no-op once the rows carry the id the file
-- sets; the loot rows (both sections) are DELETEd by (Entry, Item) and
-- re-INSERTed, the same shape `2026_09_27_04_...sql` uses, so re-applying the
-- file is safe.
-- ---------------------------------------------------------------------------

-- 1. Give each boss the loot id it already is (LootID = Entry, the convention
--    for 10759 of the DB's 12039 looted difficulty rows). Every difficulty row
--    of the entry is written: the boss resolves its row through the client's
--    fallback chain (see the header), and the DF item set is the same on every
--    difficulty - what differs on retail is the item level, i.e. item 155.
UPDATE `creature_template_difficulty`
   SET `LootID` = `Entry`
 WHERE `Entry` IN (186644, 186737, 186738, 186739)
   AND `LootID` <> `Entry`;

-- 2. The boss loot tables. `ItemType` 0 = item, `LootMode` 1 = all modes,
--    `GroupId` 0 = every row rolls on its own, `MinCount`/`MaxCount` 1.

-- --- Leymor (entry 186644, npc=186644, 6 items, 2400/5249 observed drops = 45.7%) --------------------
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((186644, 193633), (186644, 193636), (186644, 193637), (186644, 193635), (186644, 193634), (186644, 193638));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (186644, 0, 193633, 21.11, 0, 1, 0, 1, 1, 'Leymor - Unstable Arcane Loop (Finger); wowhead npc=186644 Normal 1108/5249 = 21.11%'),
    (186644, 0, 193636, 6.31, 0, 1, 0, 1, 1, 'Leymor - Cinch of Forgotten Duty (Waist); wowhead npc=186644 Normal 331/5249 = 6.31%'),
    (186644, 0, 193637, 6.27, 0, 1, 0, 1, 1, 'Leymor - Spaulders of Wild Growth (Shoulder); wowhead npc=186644 Normal 329/5249 = 6.27%'),
    (186644, 0, 193635, 5.16, 0, 1, 0, 1, 1, 'Leymor - Infused Elemental Bands (Wrist); wowhead npc=186644 Normal 271/5249 = 5.16%'),
    (186644, 0, 193634, 3.73, 0, 1, 0, 1, 1, 'Leymor - Burgeoning Seed (Trinket); wowhead npc=186644 Normal 196/5249 = 3.73%'),
    (186644, 0, 193638, 3.14, 0, 1, 0, 1, 1, 'Leymor - Ley-Line Tracer (Two-Hand); wowhead npc=186644 Normal 165/5249 = 3.14%');

-- --- Azureblade (entry 186739, npc=186739, 6 items, 2450/3511 observed drops = 69.8%) --------------------
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((186739, 193629), (186739, 193628), (186739, 193630), (186739, 193632), (186739, 193631), (186739, 212685));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (186739, 0, 193629, 40.64, 0, 1, 0, 1, 1, 'Azureblade - Cloak of Lost Devotion (Back); wowhead npc=186739 Normal 1427/3511 = 40.64%'),
    (186739, 0, 193628, 8.06, 0, 1, 0, 1, 1, 'Azureblade - Tome of Unstable Power (Trinket); wowhead npc=186739 Normal 283/3511 = 8.06%'),
    (186739, 0, 193630, 8.23, 0, 1, 0, 1, 1, 'Azureblade - Twenty-Two-League Striders (Feet); wowhead npc=186739 Normal 289/3511 = 8.23%'),
    (186739, 0, 193632, 4.93, 0, 1, 0, 1, 1, 'Azureblade - Tz''onna, Fear-Striker (One-Hand); wowhead npc=186739 Normal 173/3511 = 4.93%'),
    (186739, 0, 193631, 4.1, 0, 1, 0, 1, 1, 'Azureblade - Horizon Splitter (One-Hand); wowhead npc=186739 Normal 144/3511 = 4.1%'),
    (186739, 0, 212685, 3.82, 0, 1, 0, 1, 1, 'Azureblade - Tome of Unstable Power (Trinket); wowhead npc=186739 Normal 134/3511 = 3.82%');

-- --- Telash Greywing (entry 186737, npc=186737, 5 items, 2621/4164 observed drops = 62.9%) --------------------
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((186737, 193647), (186737, 193650), (186737, 193649), (186737, 193648), (186737, 193651));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (186737, 0, 193647, 38.3, 0, 1, 0, 1, 1, 'Telash Greywing - Custodian''s Medallion of Delusion (Neck); wowhead npc=186737 Normal 1595/4164 = 38.3%'),
    (186737, 0, 193650, 7.83, 0, 1, 0, 1, 1, 'Telash Greywing - Illusion Breaker''s Waistguard (Waist); wowhead npc=186737 Normal 326/4164 = 7.83%'),
    (186737, 0, 193649, 7.56, 0, 1, 0, 1, 1, 'Telash Greywing - Mirage Bindings (Wrist); wowhead npc=186737 Normal 315/4164 = 7.56%'),
    (186737, 0, 193648, 6.8, 0, 1, 0, 1, 1, 'Telash Greywing - Azureblade''s Work Gloves (Hands); wowhead npc=186737 Normal 283/4164 = 6.8%'),
    (186737, 0, 193651, 2.45, 0, 1, 0, 1, 1, 'Telash Greywing - Golden-Winged Rod (Two-Hand); wowhead npc=186737 Normal 102/4164 = 2.45%');

-- --- Umbrelskul (entry 186738, npc=186738, 8 items, 2112/4099 observed drops = 51.5%) --------------------
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((186738, 193644), (186738, 193642), (186738, 193643), (186738, 193641), (186738, 193645), (186738, 193646), (186738, 193639), (186738, 212684));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (186738, 0, 193644, 13.34, 0, 1, 0, 1, 1, 'Umbrelskul - Cuirass of Irreparable Madness (Chest); wowhead npc=186738 Normal 547/4099 = 13.34%'),
    (186738, 0, 193642, 11.83, 0, 1, 0, 1, 1, 'Umbrelskul - Mantle of Yearned Freedom (Shoulder); wowhead npc=186738 Normal 485/4099 = 11.83%'),
    (186738, 0, 193643, 7.95, 0, 1, 0, 1, 1, 'Umbrelskul - Stasis-Freed Leggings (Legs); wowhead npc=186738 Normal 326/4099 = 7.95%'),
    (186738, 0, 193641, 5.81, 0, 1, 0, 1, 1, 'Umbrelskul - Headwrap of the Abandoned (Head); wowhead npc=186738 Normal 238/4099 = 5.81%'),
    (186738, 0, 193645, 4.51, 0, 1, 0, 1, 1, 'Umbrelskul - Crystalized Bulwark (Shield); wowhead npc=186738 Normal 185/4099 = 4.51%'),
    (186738, 0, 193646, 3.46, 0, 1, 0, 1, 1, 'Umbrelskul - Refraction''s Edge (One-Hand); wowhead npc=186738 Normal 142/4099 = 3.46%'),
    (186738, 0, 193639, 3.12, 0, 1, 0, 1, 1, 'Umbrelskul - Umbrelskul''s Fractured Heart (Trinket); wowhead npc=186738 Normal 128/4099 = 3.12%'),
    (186738, 0, 212684, 1.49, 0, 1, 0, 1, 1, 'Umbrelskul - Umbrelskul''s Fractured Heart (Trinket); wowhead npc=186738 Normal 61/4099 = 1.49%');

-- ---------------------------------------------------------------------------
-- 3. The client's own quest-item rows for the same four bosses.
--
-- `world.creature_questitem` (the client's per-creature QuestItem list) names
-- these seven items on the four boss entries; `quest_objectives` (Type 1) names
-- the quest that wants each one and how many, and every one of those quests
-- exists in this DB's `quest_template`. None of the seven has a row in
-- `creature_loot_template` *or* `reference_loot_template` anywhere, so with
-- LootID 0 on the carriers they were unobtainable - the same defect item 120's
-- file fixed for its "A" pairs (a carrier that has a loot table). Here the
-- carrier is a boss this file has just given a loot id, so the row is exactly
-- what is missing. `QuestRequired = 1`, so the core hands the item only to a
-- player who is on that quest at the time of the kill (`LootStoreItem::Roll` ->
-- `LootItem::AllowedForPlayer` -> `Player::HasQuestForItem`); the rate is the
-- same wowhead observation the gear rows use.
--
-- What is deliberately NOT here: 220737 "Storm Spirit". The client declares it
-- on *all 44* entries of the map (idx 0 and 1 of each), so it is a trash-loot
-- decision, and the other 40 carriers still have LootID 0. Same for the two
-- trash-only declarations (201835 on Tarasek Looter 187242, 201829 on Nullmagic
-- Hornswog 187246), and for the same items as declared on creatures outside
-- this map (194449 on 176199/176201/176202, 199822 on dozens).
-- ---------------------------------------------------------------------------

DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((186644, 194449), (186737, 192126), (186738, 193403), (186738, 193415), (186738, 198514), (186738, 199822), (186738, 202002));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (186644, 0, 194449, 0.02, 1, 1, 0, 1, 1, 'Giant Core x5 quest 66950; creature_questitem 186644; wowhead npc=186644 Normal 1/5249 = 0.02%'),
    (186737, 0, 192126, 0.24, 1, 1, 0, 1, 1, 'Intact Dracthyr Weapon x25 quest 66517; creature_questitem 186737; wowhead npc=186737 Normal 10/4164 = 0.24%'),
    (186738, 0, 193403, 5.12, 1, 1, 0, 1, 1, 'Crystalline Focus x1 quest 66865; creature_questitem 186738; wowhead npc=186738 Normal 210/4099 = 5.12%'),
    (186738, 0, 193415, 4.03, 1, 1, 0, 1, 1, 'Sindragosa''s Records x1 quest 66873; creature_questitem 186738; wowhead npc=186738 Normal 165/4099 = 4.03%'),
    (186738, 0, 198514, 5.22, 1, 1, 0, 1, 1, 'The Sealed Vault x1 quest 70170; creature_questitem 186738; wowhead npc=186738 Normal 214/4099 = 5.22%'),
    (186738, 0, 199822, 0.29, 1, 1, 0, 1, 1, 'Impressive Dragon Skull x5 quest 70779; creature_questitem 186738; wowhead npc=186738 Normal 12/4099 = 0.29%'),
    (186738, 0, 202002, 0.02, 1, 1, 0, 1, 1, 'Enlightened Renascence x4 quest 72528; creature_questitem 186738; wowhead npc=186738 Normal 1/4099 = 0.02%');

-- ---------------------------------------------------------------------------
-- VERIFICATION - a real kill on a slice stack, before and after this file.
-- Stack `azureloot` (a reflink clone of the live world DB), 2026-09-27, binary
-- rev 4a62116b69+ (the slice's own build). Every quoted line is from that
-- stack's Server.log. The probe is slice-local instrumentation added to
-- `Unit::Kill` that prints the victim, its loot id and the items the kill put
-- into the creature's personal-loot map; it is NOT part of this file or of the
-- shipped tree, and it is what makes a kill readable without a game client.
--
-- SCENE, slice only and never shipped: (a) the four pool bots were put into one
-- group (`characters.groups`/`group_member`) and raised to level 70, because an
-- all-bot party in an instance fights only what attacks it
-- (`BotAI::ResolvePartyAssistTarget`, BotAI.cpp:593-700 - "no scan for a nearby
-- enemy"); (b) every map-2515 creature's `HealthModifier`/`DamageModifier` at
-- difficulties 0/1/2/23 was set to 0.002/0.02 so the encounter finishes inside a
-- slice-sized window. Neither touches the loot path - `Unit::Kill` reads
-- `creature_template_difficulty.LootID`, not health or damage - and this file
-- changes no creature stats.
--
-- BEFORE (this file not applied: ctd.LootID = 0 and 0 loot rows for all four
-- bosses, re-read on the slice at that moment):
--   [LOOTPROBE] kill of Leymor (entry 186644, guid
--     Creature-0-1-2515-0-186644-0000000013) by Furybot: loot id 0,
--     0 item(s) in the personal loot map:
--   Same line for the three Arcane Tenders and two Bubbling Saplings that died
--   on the way (`loot id 0, 0 item(s)`). Control that the probe itself is
--   sound, from a map-0 kill on the same stack:
--     kill of Stone Maw Basilisk (entry 688) by Hadrian: loot id 688,
--     2 item(s) in the personal loot map: 1701x1 3918x1
--
-- AFTER (this file applied by the worldserver's own updater - the boot log says
-- `Applying update "2026_09_27_14_world_azure_vault_boss_loot.sql" '160DF52'`
-- and `Loaded 310961 creature loot templates`, 32 more than the 310929 before;
-- ctd.LootID = 186644/186737/186738/186739 and the file's 32 rows are in the
-- slice's world DB):
--   [LOOTPROBE] kill of Leymor (entry 186644, guid
--     Creature-0-1-2515-0-186644-0000000013) by Furybot: loot id 186644,
--     1 item(s) in the personal loot map: 193633x1
--   i.e. the same kill, same party, same scene, now opens a loot window holding
--   item 193633 "Unstable Arcane Loop" - the 21.11% row of section 2.
--
-- NOT OBSERVED, and left honest: (1) the party had not picked the item up when
-- the run was stopped, so the bag/`item_instance` half is unobserved (the same
-- stack does log pickups for looted items elsewhere, e.g. `Bot 'Hadrian' keeps
-- item 2362 (Worn Wooden Shield): protection gear for its Tank set`); (2) a
-- single kill is one sample - with the source's rates the ring appears in ~21%
-- of kills, so "no item" on some kills is the data, not a defect; (3) only
-- Leymor was killed: Azureblade and Umbrelskul have no `ScriptName` in this tree
-- (item 138), so their rows can only be inspected, not yet killed, and Telash
-- sits behind the Book of Translocation (item 141).
-- ---------------------------------------------------------------------------
