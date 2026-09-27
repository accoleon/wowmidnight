-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_27_00_world_stranglethorn_quest_item_sources.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- The `no_drop_source` bucket of the triage ledger, five of its six live items.
-- `characters.bot_problematic_quests`, reason `no_drop_source`, `fixed = 0`,
-- read 2026-09-27 04:22 UTC: 12 rows / 129 hits over six (quest, item) pairs.
-- Five of those six are the group below - a quest ITEM objective whose item the
-- client's own creature-quest-item list (`world.creature_questitem`, imported
-- from the client's `Creature.db2` `QuestItem` array by TDB's wdb import) says
-- the creature the *guide itself* sends the bot to kill carries, while
-- `world.creature_loot_template` has no row for it:
--
--   quest 26743 Sacred to the Bloodscalp  -> 60270/60271/60272 from 702 Bloodscalp Scavenger
--   quest 26730 You Can Take the Murloc.. -> 60274            from 4457-4461 Murkgill *
--   quest 26818 Plush Pelts               -> 58812            from 772  Stranglethorn Tigress
--   quest 26818 Plush Pelts               -> 58813            from 1713 Elder Shadowmaw Panther
--   quest 26816 Recipe for Disaster       -> 58901            from 1490 Zanzil Witch Doctor
--
-- [L] measured on the live world DB (2026-09-27). For each of those items the
--     item is absent from *every* source the core can hand an item out of:
--       creature_loot_template (direct, and one and two `reference_loot_template`
--         levels down), gameobject_loot_template (direct and one reference level),
--         item_loot_template, spell_loot_template, skinning_loot_template,
--         pickpocketing_loot_template, prospecting/milling/disenchant/fishing/mail,
--         npc_vendor, gameobject_questitem, quest_template.StartItem,
--         quest_template.RewardItem1..4, quest_reward_choice_items,
--         quest_template_addon.ProvidedItemCount and `item_template_addon.
--         QuestLogItemId`. The one table that *does* name them is
--         `creature_questitem` (60270/60271/60272 -> 702; 60274 -> 4457-4461;
--         58812 -> 772; 58813 -> 1713; 58901 -> 1490).
-- [C] client data through dev-tools/wowdb2: no `SpellEffect` row has
--     `EffectItemType` equal to any of the five (i.e. no spell creates them -
--     unlike 59147/59148/60291, see the sibling note in the slice report), and
--     `SpellName` has nothing to do with them. So the client itself says these
--     five are creature loot, not spell output.
-- [L] the guide agrees with the client, independently: `characters.bot_guide_step`
--     pairs exactly these kills with exactly these collects -
--       `kill 702 Bloodscalp Scavenger`  + `collect 26743/1 60270` (and /2, /3)
--       `kill 4457 Murkgill Forager`     + `collect 26730/1 60274`
--       `kill 772 Stranglethorn Tigress` + `collect 26818/1 58812`
--       `kill 1713 Elder Shadowmaw Panther` + `collect 26818/2 58813`
--       `kill 1490 Zanzil Witch Doctor`  + `collect 26816/1 58901`
-- [L] the row shape below is this DB's own idiom, not an invention. Over the
--     4,263 (creature, item) pairs that `creature_questitem` names on a creature
--     whose LootID has rows, 3,084 already have the item in that loot table
--     (directly or through one reference level) - and of those matched rows
--     6,020 are `QuestRequired = 1` against 20 that are not, and the dominant
--     shape is `Chance = 100, GroupId = 0, MinCount = 1, MaxCount = 1,
--     LootMode = 1` (1,993 of the Chance = 100 rows). The five creatures' own
--     tables still carry the *legacy* quest items in exactly this shape
--     (702 -> 1519/3901/3915 at QuestRequired = 1), i.e. TDB kept the row
--     pattern and lost the modern items when the Cata quests replaced them.
-- [L] each of the 11 loot ids below (702, 772, 1713, 1490, 4457-4461) is
--     referenced by exactly one `creature_template_difficulty` row - the
--     creature the client and the guide both name - so no row here can leak
--     onto another creature.
--
-- The rows are quantities of 1 per kill: the objectives are 1x (26743, 26816),
-- 4x (26818), 6x (26730). `QuestRequired = 1` is what keeps the drop from being
-- rolled for a player who is not on the quest (and is what the hunt's own
-- `GetItemSourceCreatures` filters on for the *accept* path, where the quest
-- cannot be handed out by an item that needs it).
--
-- Not in this file: **26630** (59147 Cow Head, 59148 Oversized Pirate Hat) and
-- **26746** (60291 Tkashi Fetish x8). Those three are *not* creature loot - the
-- client says eight spells create them (`Looks Like a Tauren Pirate to Me:
-- Bossy's Sacrifice` / `: Create Hat` spell 81311/81315 and `A Lashtail
-- Hatchling: Create Fetish (A)` 82324), and no row in the world DB casts any of
-- them. They are data gaps of a different shape (an interaction / a summoned
-- creature's scripted dig) and are reported, not staged, by this slice.
-- ---------------------------------------------------------------------------

-- 26743 "Sacred to the Bloodscalp": the three idol objectives the guide farms
-- off 702 Bloodscalp Scavenger (client `creature_questitem` 702 idx 0/1/2).
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND `Entry` = 702 AND `Item` IN (60270, 60271, 60272);
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`) VALUES
(702, 0, 60270, 100, 1, 1, 0, 1, 1, 'quest 26743 Icon of Tsul''Kalu - creature_questitem 702 idx 0; the loot row the client names was missing'),
(702, 0, 60271, 100, 1, 1, 0, 1, 1, 'quest 26743 Icon of Mahamba - creature_questitem 702 idx 1; the loot row the client names was missing'),
(702, 0, 60272, 100, 1, 1, 0, 1, 1, 'quest 26743 Icon of Pogeyan - creature_questitem 702 idx 2; the loot row the client names was missing');

-- 26730 "You Can Take the Murloc Out of the Ocean...": Sea Salt off the five
-- Murkgill murlocs the client lists it on (the guide farms 4457).
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND `Entry` IN (4457, 4458, 4459, 4460, 4461) AND `Item` = 60274;
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`) VALUES
(4457, 0, 60274, 100, 1, 1, 0, 1, 1, 'quest 26730 Sea Salt - creature_questitem 4457 idx 0; the loot row the client names was missing'),
(4458, 0, 60274, 100, 1, 1, 0, 1, 1, 'quest 26730 Sea Salt - creature_questitem 4458 idx 0; the loot row the client names was missing'),
(4459, 0, 60274, 100, 1, 1, 0, 1, 1, 'quest 26730 Sea Salt - creature_questitem 4459 idx 0; the loot row the client names was missing'),
(4460, 0, 60274, 100, 1, 1, 0, 1, 1, 'quest 26730 Sea Salt - creature_questitem 4460 idx 0; the loot row the client names was missing'),
(4461, 0, 60274, 100, 1, 1, 0, 1, 1, 'quest 26730 Sea Salt - creature_questitem 4461 idx 0; the loot row the client names was missing');

-- 26818 "Plush Pelts": the tigress and the panther furs the guide farms off
-- 772 / 1713 (both also list them in `creature_questitem`).
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND `Entry` IN (772, 1713) AND `Item` IN (58812, 58813);
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`) VALUES
(772,  0, 58812, 100, 1, 1, 0, 1, 1, 'quest 26818 Supple Tigress Fur - creature_questitem 772 idx 0; the loot row the client names was missing'),
(1713, 0, 58813, 100, 1, 1, 0, 1, 1, 'quest 26818 Velvety Panther Fur - creature_questitem 1713 idx 0; the loot row the client names was missing');

-- 26816 "Recipe for Disaster": Zanzil's Formulation off 1490 Zanzil Witch Doctor.
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND `Entry` = 1490 AND `Item` = 58901;
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`) VALUES
(1490, 0, 58901, 100, 1, 1, 0, 1, 1, 'quest 26816 Zanzil''s Formulation - creature_questitem 1490 idx 0; the loot row the client names was missing');
