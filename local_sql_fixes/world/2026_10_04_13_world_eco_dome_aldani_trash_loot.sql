-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_10_04_13_world_eco_dome_aldani_trash_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- ROADMAP ITEM 154 (decision r14, 2026-09-29: "the trash of the sampled maps
-- after the boss pass"; user decisions 2026-10-04 in the session digest: all
-- wowhead-observed drops plus the client quest items, one pass; per-mob rows).
-- This is Eco-Dome Al'dani (map 2830), one of the 11 sampled maps whose non-boss
-- creatures carried no loot at all (measured 2026-09-27: every spawned entry
-- had LootID = 0 and no creature_loot_template row).
--
-- THE SOURCE OF EVERY NUMBER IN THIS FILE
--   * The per-NPC wowhead page https://www.wowhead.com/npc=<entry> , whose
--     server-rendered "drops" listview carries an observed count and
--     denominator per difficulty (mode 1 = Normal, the one used here). Each
--     row Comment quotes the raw count/outof, so a reviewer can re-derive it:
--       Chance = count / outof * 100, rounded to 2 decimals.
--     Calibration: 2026_09_27_14_world_azure_vault_boss_loot.sql row 193633
--     reads wowhead Normal 1108/5249 as 21.11. Every id here was read from
--     the live page listview JSON on 2026-10-04; none is invented.
--   * The quest-item rows (QuestRequired = 1, Chance = 100) are the client own
--     declaration (world.creature_questitem, imported from Creature.db2), the
--     same idiom item 120 file uses - no wowhead rate is used for them.
--   * The per-mob denominator means each observed item is that mob own drop,
--     not a dungeon-wide pool: e.g. Arcane Construct 186740 and Crystal Fury
--     187160 carry different lists AND different denominators.
--   * An observation below 0.005% rounds to Chance = 0.00 and is dropped (it
--     could never drop); such rows are absent from this file.
--
-- ROW SHAPE (the Azure Vault / 2026_09_29_80 idiom)
--   ItemType 0 = item, LootMode 1 = every mode, GroupId 0 = each row rolls on
--   its own kill (so a kill can yield nothing), MinCount/MaxCount 1.
--   QuestRequired 0 = gear/junk, 1 = gated to a player who needs the item.
--
-- THIS FILE (map 2830 Eco-Dome Al'dani)
--   11 trash mobs carry 12 quest-item and 154 observed rows.
--   No source at all (no wowhead observation, no client quest item) - nothing
--   authored for: 235127, 237454, 237514, 238392, 239058, 239223, 243716, 243721, 244927, 245411, 245412, 245414.
--
-- DELIBERATELY NOT IN THIS FILE
--   * Bosses - their loot is in 2026_09_29_70..78 (quest items) and 80..88 (gear);
--     the Azure Vault in 2026_09_27_14.
--   * Trigger/object entries (creature_template.type = 10) - not killable trash.
--   * Entries shared with another map of this pass are authored once, in the
--     lowest-numbered map file whose spawn set contains them.
--
-- IDEMPOTENT. The LootID UPDATE is a no-op once the rows carry the id the file
-- sets; the loot rows are DELETEd by Entry and re-INSERTed, so re-applying the
-- file is safe and reproduces exactly these rows.
-- ---------------------------------------------------------------------------

-- 1. Give every authored trash mob the loot id it already is (LootID = Entry).
--    Every difficulty row is written so the client fallback chain (Keystone 8
--    -> Mythic 23 -> Heroic 2 -> Normal 1; Timewalking 24 -> Heroic 2) reads it.
UPDATE `creature_template_difficulty`
   SET `LootID` = `Entry`
 WHERE `Entry` IN (234870, 234872, 234883, 234912, 234933, 234957, 234960, 234962, 236995, 242209, 242631)
   AND `LootID` <> `Entry`;

-- 2. Remove any rows this file owns (idempotency), then insert.
DELETE FROM `creature_loot_template`
 WHERE `ItemType` = 0
   AND `Entry` IN (234870, 234872, 234883, 234912, 234933, 234957, 234960, 234962, 236995, 242209, 242631);

-- 3. The client quest-item declarations on trash carriers (Chance 100, gated).
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (234870, 0, 220737, 100, 1, 1, 0, 1, 1, 'Invading Mite - Storm Spirit x1 quest 81993; creature_questitem 234870; Chance 100 = item 120 idiom'),
    (234872, 0, 220737, 100, 1, 1, 0, 1, 1, 'Wastelander Phaseblade - Storm Spirit x1 quest 81993; creature_questitem 234872; Chance 100 = item 120 idiom'),
    (234883, 0, 220737, 100, 1, 1, 0, 1, 1, 'Voracious Gorger - Storm Spirit x1 quest 81993; creature_questitem 234883; Chance 100 = item 120 idiom'),
    (234912, 0, 220737, 100, 1, 1, 0, 1, 1, 'Ravaging Scavenger - Storm Spirit x1 quest 81993; creature_questitem 234912; Chance 100 = item 120 idiom'),
    (234933, 0, 220737, 100, 1, 1, 0, 1, 1, 'Taah''bat - Storm Spirit x1 quest 81993; creature_questitem 234933; Chance 100 = item 120 idiom'),
    (234933, 0, 225741, 100, 1, 1, 0, 1, 1, 'Taah''bat - Titan Disc Fragment x1 quest 82678; creature_questitem 234933; Chance 100 = item 120 idiom'),
    (234957, 0, 220737, 100, 1, 1, 0, 1, 1, 'Wastelander Ritualist - Storm Spirit x1 quest 81993; creature_questitem 234957; Chance 100 = item 120 idiom'),
    (234960, 0, 220737, 100, 1, 1, 0, 1, 1, 'Tamed Ruinstalker - Storm Spirit x1 quest 81993; creature_questitem 234960; Chance 100 = item 120 idiom'),
    (234962, 0, 220737, 100, 1, 1, 0, 1, 1, 'Wastelander Farstalker - Storm Spirit x1 quest 81993; creature_questitem 234962; Chance 100 = item 120 idiom'),
    (236995, 0, 220737, 100, 1, 1, 0, 1, 1, 'Ravenous Destroyer - Storm Spirit x1 quest 81993; creature_questitem 236995; Chance 100 = item 120 idiom'),
    (242209, 0, 220737, 100, 1, 1, 0, 1, 1, 'Overgorged Mite - Storm Spirit x1 quest 81993; creature_questitem 242209; Chance 100 = item 120 idiom'),
    (242631, 0, 220737, 100, 1, 1, 0, 1, 1, 'Overcharged Sentinel - Storm Spirit x1 quest 81993; creature_questitem 242631; Chance 100 = item 120 idiom');

-- 4. Every wowhead-observed Normal drop of each mob (Chance = count/outof*100).
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (234870, 0, 238799, 81.04, 0, 1, 0, 1, 1, 'Invading Mite - Harrowed Ichor; wowhead npc=234870 Normal 966/1192 = 81.04%'),
    (234870, 0, 238800, 18.96, 0, 1, 0, 1, 1, 'Invading Mite - Soggy Bone Splinters; wowhead npc=234870 Normal 226/1192 = 18.96%'),
    (234872, 0, 220307, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Moth-Ridden Robe; wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 220308, 0.19, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Moth-Ridden Slippers; wowhead npc=234872 Normal 3/1619 = 0.19%'),
    (234872, 0, 220309, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Moth-Ridden Mitts; wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 220310, 0.19, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Moth-Ridden Hood; wowhead npc=234872 Normal 3/1619 = 0.19%'),
    (234872, 0, 220312, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Moth-Ridden Stole; wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 220313, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Moth-Ridden Waistwrap; wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 220314, 0.19, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Moth-Ridden Armlets; wowhead npc=234872 Normal 3/1619 = 0.19%'),
    (234872, 0, 220315, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Distressed Jerkin; wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 220317, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Distressed Grips; wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 220318, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Distressed Visor; wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 220319, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Distressed Breeches; wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 220320, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Distressed Shoulderpads; wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 220321, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Distressed Belt; wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 220325, 0.19, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Pierced Gloves; wowhead npc=234872 Normal 3/1619 = 0.19%'),
    (234872, 0, 220326, 0.37, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Pierced Helm; wowhead npc=234872 Normal 6/1619 = 0.37%'),
    (234872, 0, 220327, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Pierced Jambeaux; wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 220328, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Pierced Spaulders; wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 220329, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Pierced Clasp; wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 220330, 0.25, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Pierced Armguards; wowhead npc=234872 Normal 4/1619 = 0.25%'),
    (234872, 0, 220332, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Begrimed Sabatons; wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 220333, 0.25, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Begrimed Gauntlets; wowhead npc=234872 Normal 4/1619 = 0.25%'),
    (234872, 0, 220334, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Begrimed Greathelm; wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 220335, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Begrimed Legguards; wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 220336, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Begrimed Spaulders; wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 220337, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Begrimed Greatbelt; wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 222654, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Ace of Symbiosis (q3); wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 222656, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Three of Symbiosis (q3); wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 222657, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Four of Symbiosis (q3); wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 222658, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Five of Symbiosis (q3); wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 222659, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Six of Symbiosis (q3); wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 222660, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Seven of Symbiosis (q3); wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 222661, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Eight of Symbiosis (q3); wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 222670, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Eight of Radiance (q3); wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 222673, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Two of Vivacity (q3); wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 222674, 0.19, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Three of Vivacity (q3); wowhead npc=234872 Normal 3/1619 = 0.19%'),
    (234872, 0, 222675, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Four of Vivacity (q3); wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 222676, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Five of Vivacity (q3); wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 222677, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Six of Vivacity (q3); wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 222682, 0.06, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Two of Ascension (q3); wowhead npc=234872 Normal 1/1619 = 0.06%'),
    (234872, 0, 222804, 2.22, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Weavercloth Bolt (q2); wowhead npc=234872 Normal 36/1619 = 2.22%'),
    (234872, 0, 222805, 0.56, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Weavercloth Bolt (q2); wowhead npc=234872 Normal 9/1619 = 0.56%'),
    (234872, 0, 224824, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Duskweave (q2); wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 224826, 0.19, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Dawnweave (q2); wowhead npc=234872 Normal 3/1619 = 0.19%'),
    (234872, 0, 224828, 4.14, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Weavercloth (q2); wowhead npc=234872 Normal 67/1619 = 4.14%'),
    (234872, 0, 228231, 0.99, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Weavercloth (q2); wowhead npc=234872 Normal 16/1619 = 0.99%'),
    (234872, 0, 228232, 0.62, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Weavercloth (q2); wowhead npc=234872 Normal 10/1619 = 0.62%'),
    (234872, 0, 228233, 0.31, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Duskweave (q2); wowhead npc=234872 Normal 5/1619 = 0.31%'),
    (234872, 0, 228234, 0.19, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Duskweave (q2); wowhead npc=234872 Normal 3/1619 = 0.19%'),
    (234872, 0, 228235, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Dawnweave (q2); wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234872, 0, 228236, 0.12, 0, 1, 0, 1, 1, 'Wastelander Phaseblade - Dawnweave (q2); wowhead npc=234872 Normal 2/1619 = 0.12%'),
    (234883, 0, 212667, 0.19, 0, 1, 0, 1, 1, 'Voracious Gorger - Gloom Chitin (q1); wowhead npc=234883 Normal 1/529 = 0.19%'),
    (234883, 0, 212674, 0.19, 0, 1, 0, 1, 1, 'Voracious Gorger - Sunless Carapace (q3); wowhead npc=234883 Normal 1/529 = 0.19%'),
    (234883, 0, 223512, 0.19, 0, 1, 0, 1, 1, 'Voracious Gorger - Basically Beef (q1); wowhead npc=234883 Normal 1/529 = 0.19%'),
    (234883, 0, 224780, 0.19, 0, 1, 0, 1, 1, 'Voracious Gorger - Toughened Tempest Pelt (q3); wowhead npc=234883 Normal 1/529 = 0.19%'),
    (234883, 0, 238799, 59.74, 0, 1, 0, 1, 1, 'Voracious Gorger - Harrowed Ichor; wowhead npc=234883 Normal 316/529 = 59.74%'),
    (234883, 0, 238800, 34.78, 0, 1, 0, 1, 1, 'Voracious Gorger - Soggy Bone Splinters; wowhead npc=234883 Normal 184/529 = 34.78%'),
    (234883, 0, 238801, 5.1, 0, 1, 0, 1, 1, 'Voracious Gorger - Mite-Kissed Silver Tooth; wowhead npc=234883 Normal 27/529 = 5.1%'),
    (234912, 0, 212667, 0.1, 0, 1, 0, 1, 1, 'Ravaging Scavenger - Gloom Chitin (q1); wowhead npc=234912 Normal 1/975 = 0.1%'),
    (234912, 0, 238799, 61.64, 0, 1, 0, 1, 1, 'Ravaging Scavenger - Harrowed Ichor; wowhead npc=234912 Normal 601/975 = 61.64%'),
    (234912, 0, 238800, 33.54, 0, 1, 0, 1, 1, 'Ravaging Scavenger - Soggy Bone Splinters; wowhead npc=234912 Normal 327/975 = 33.54%'),
    (234912, 0, 238801, 4.72, 0, 1, 0, 1, 1, 'Ravaging Scavenger - Mite-Kissed Silver Tooth; wowhead npc=234912 Normal 46/975 = 4.72%'),
    (234933, 0, 242476, 1.13, 0, 1, 0, 1, 1, 'Taah''bat - Taah''bat''s Desert Carbine (q3); wowhead npc=234933 Normal 6/533 = 1.13%'),
    (234933, 0, 242477, 5.25, 0, 1, 0, 1, 1, 'Taah''bat - Wasteland Devotee''s Wrappings (q3); wowhead npc=234933 Normal 28/533 = 5.25%'),
    (234933, 0, 242479, 3.38, 0, 1, 0, 1, 1, 'Taah''bat - Girdle of Absolute Faith (q3); wowhead npc=234933 Normal 18/533 = 3.38%'),
    (234933, 0, 242481, 0.38, 0, 1, 0, 1, 1, 'Taah''bat - Spellstrike Warplance (q3); wowhead npc=234933 Normal 2/533 = 0.38%'),
    (234933, 0, 242482, 3.94, 0, 1, 0, 1, 1, 'Taah''bat - Reinforced Stalkerhide Vest (q3); wowhead npc=234933 Normal 21/533 = 3.94%'),
    (234933, 0, 242483, 2.63, 0, 1, 0, 1, 1, 'Taah''bat - Greaves of the Wild Pair (q3); wowhead npc=234933 Normal 14/533 = 2.63%'),
    (234933, 0, 242495, 4.69, 0, 1, 0, 1, 1, 'Taah''bat - Incorporeal Warpclaw (q3); wowhead npc=234933 Normal 25/533 = 4.69%'),
    (234957, 0, 220309, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Moth-Ridden Mitts; wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 220310, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Moth-Ridden Hood; wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 220311, 0.23, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Moth-Ridden Leggings; wowhead npc=234957 Normal 2/871 = 0.23%'),
    (234957, 0, 220312, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Moth-Ridden Stole; wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 220314, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Moth-Ridden Armlets; wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 220315, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Distressed Jerkin; wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 220317, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Distressed Grips; wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 220319, 0.23, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Distressed Breeches; wowhead npc=234957 Normal 2/871 = 0.23%'),
    (234957, 0, 220321, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Distressed Belt; wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 220322, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Distressed Bracers; wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 220323, 0.23, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Pierced Hauberk; wowhead npc=234957 Normal 2/871 = 0.23%'),
    (234957, 0, 220324, 0.34, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Pierced Sabatons; wowhead npc=234957 Normal 3/871 = 0.34%'),
    (234957, 0, 220326, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Pierced Helm; wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 220328, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Pierced Spaulders; wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 220329, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Pierced Clasp; wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 220330, 0.23, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Pierced Armguards; wowhead npc=234957 Normal 2/871 = 0.23%'),
    (234957, 0, 220331, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Begrimed Breastplate; wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 220334, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Begrimed Greathelm; wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 220335, 0.34, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Begrimed Legguards; wowhead npc=234957 Normal 3/871 = 0.34%'),
    (234957, 0, 222656, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Three of Symbiosis (q3); wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 222664, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Two of Radiance (q3); wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 222672, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Ace of Vivacity (q3); wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 222674, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Three of Vivacity (q3); wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 222675, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Four of Vivacity (q3); wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 222678, 0.23, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Seven of Vivacity (q3); wowhead npc=234957 Normal 2/871 = 0.23%'),
    (234957, 0, 222804, 1.38, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Weavercloth Bolt (q2); wowhead npc=234957 Normal 12/871 = 1.38%'),
    (234957, 0, 222805, 0.69, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Weavercloth Bolt (q2); wowhead npc=234957 Normal 6/871 = 0.69%'),
    (234957, 0, 224828, 4.13, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Weavercloth (q2); wowhead npc=234957 Normal 36/871 = 4.13%'),
    (234957, 0, 228231, 0.69, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Weavercloth (q2); wowhead npc=234957 Normal 6/871 = 0.69%'),
    (234957, 0, 228232, 0.69, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Weavercloth (q2); wowhead npc=234957 Normal 6/871 = 0.69%'),
    (234957, 0, 228233, 0.23, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Duskweave (q2); wowhead npc=234957 Normal 2/871 = 0.23%'),
    (234957, 0, 228234, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Duskweave (q2); wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234957, 0, 228235, 0.11, 0, 1, 0, 1, 1, 'Wastelander Ritualist - Dawnweave (q2); wowhead npc=234957 Normal 1/871 = 0.11%'),
    (234960, 0, 212664, 0.25, 0, 1, 0, 1, 1, 'Tamed Ruinstalker - Stormcharged Leather (q1); wowhead npc=234960 Normal 2/802 = 0.25%'),
    (234960, 0, 238877, 60.6, 0, 1, 0, 1, 1, 'Tamed Ruinstalker - Hollow Mandible; wowhead npc=234960 Normal 486/802 = 60.6%'),
    (234960, 0, 238878, 34.66, 0, 1, 0, 1, 1, 'Tamed Ruinstalker - Shadow-Touched Fang; wowhead npc=234960 Normal 278/802 = 34.66%'),
    (234960, 0, 238879, 4.49, 0, 1, 0, 1, 1, 'Tamed Ruinstalker - Cracked Void Carapace; wowhead npc=234960 Normal 36/802 = 4.49%'),
    (234962, 0, 220307, 0.22, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Moth-Ridden Robe; wowhead npc=234962 Normal 2/923 = 0.22%'),
    (234962, 0, 220308, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Moth-Ridden Slippers; wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 220313, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Moth-Ridden Waistwrap; wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 220314, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Moth-Ridden Armlets; wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 220318, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Distressed Visor; wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 220319, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Distressed Breeches; wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 220320, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Distressed Shoulderpads; wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 220321, 0.22, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Distressed Belt; wowhead npc=234962 Normal 2/923 = 0.22%'),
    (234962, 0, 220322, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Distressed Bracers; wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 220325, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Pierced Gloves; wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 220328, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Pierced Spaulders; wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 220329, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Pierced Clasp; wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 220332, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Begrimed Sabatons; wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 220334, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Begrimed Greathelm; wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 220336, 0.22, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Begrimed Spaulders; wowhead npc=234962 Normal 2/923 = 0.22%'),
    (234962, 0, 220338, 0.22, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Begrimed Vambraces; wowhead npc=234962 Normal 2/923 = 0.22%'),
    (234962, 0, 222654, 0.22, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Ace of Symbiosis (q3); wowhead npc=234962 Normal 2/923 = 0.22%'),
    (234962, 0, 222657, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Four of Symbiosis (q3); wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 222658, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Five of Symbiosis (q3); wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 222659, 0.22, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Six of Symbiosis (q3); wowhead npc=234962 Normal 2/923 = 0.22%'),
    (234962, 0, 222670, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Eight of Radiance (q3); wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 222673, 0.22, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Two of Vivacity (q3); wowhead npc=234962 Normal 2/923 = 0.22%'),
    (234962, 0, 222675, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Four of Vivacity (q3); wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 222683, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Three of Ascension (q3); wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 222686, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Six of Ascension (q3); wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 222687, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Seven of Ascension (q3); wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 222804, 2.28, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Weavercloth Bolt (q2); wowhead npc=234962 Normal 21/923 = 2.28%'),
    (234962, 0, 222805, 0.43, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Weavercloth Bolt (q2); wowhead npc=234962 Normal 4/923 = 0.43%'),
    (234962, 0, 224824, 0.22, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Duskweave (q2); wowhead npc=234962 Normal 2/923 = 0.22%'),
    (234962, 0, 224826, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Dawnweave (q2); wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 224828, 6.5, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Weavercloth (q2); wowhead npc=234962 Normal 60/923 = 6.5%'),
    (234962, 0, 228231, 1.41, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Weavercloth (q2); wowhead npc=234962 Normal 13/923 = 1.41%'),
    (234962, 0, 228232, 0.22, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Weavercloth (q2); wowhead npc=234962 Normal 2/923 = 0.22%'),
    (234962, 0, 228233, 0.11, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Duskweave (q2); wowhead npc=234962 Normal 1/923 = 0.11%'),
    (234962, 0, 228235, 0.22, 0, 1, 0, 1, 1, 'Wastelander Farstalker - Dawnweave (q2); wowhead npc=234962 Normal 2/923 = 0.22%'),
    (236995, 0, 238799, 64.48, 0, 1, 0, 1, 1, 'Ravenous Destroyer - Harrowed Ichor; wowhead npc=236995 Normal 236/366 = 64.48%'),
    (236995, 0, 238875, 31.69, 0, 1, 0, 1, 1, 'Ravenous Destroyer - Twisted Sediment; wowhead npc=236995 Normal 116/366 = 31.69%'),
    (236995, 0, 238876, 3.83, 0, 1, 0, 1, 1, 'Ravenous Destroyer - Malicious Mandible; wowhead npc=236995 Normal 14/366 = 3.83%'),
    (242209, 0, 238799, 60.88, 0, 1, 0, 1, 1, 'Overgorged Mite - Harrowed Ichor; wowhead npc=242209 Normal 235/386 = 60.88%'),
    (242209, 0, 238800, 36.27, 0, 1, 0, 1, 1, 'Overgorged Mite - Soggy Bone Splinters; wowhead npc=242209 Normal 140/386 = 36.27%'),
    (242209, 0, 238801, 2.85, 0, 1, 0, 1, 1, 'Overgorged Mite - Mite-Kissed Silver Tooth; wowhead npc=242209 Normal 11/386 = 2.85%'),
    (242631, 0, 220246, 2.68, 0, 1, 0, 1, 1, 'Overcharged Sentinel - Humming Power Core; wowhead npc=242631 Normal 19/708 = 2.68%'),
    (242631, 0, 220302, 24.86, 0, 1, 0, 1, 1, 'Overcharged Sentinel - Fractured Casing; wowhead npc=242631 Normal 176/708 = 24.86%'),
    (242631, 0, 220361, 42.23, 0, 1, 0, 1, 1, 'Overcharged Sentinel - Sharpened Steel Implement; wowhead npc=242631 Normal 299/708 = 42.23%'),
    (242631, 0, 238883, 45.2, 0, 1, 0, 1, 1, 'Overcharged Sentinel - Dimly Glowing Scrap; wowhead npc=242631 Normal 320/708 = 45.2%'),
    (242631, 0, 238884, 23.31, 0, 1, 0, 1, 1, 'Overcharged Sentinel - Machine Remnant; wowhead npc=242631 Normal 165/708 = 23.31%'),
    (242631, 0, 238885, 1.98, 0, 1, 0, 1, 1, 'Overcharged Sentinel - Unstable Power Source; wowhead npc=242631 Normal 14/708 = 1.98%');
