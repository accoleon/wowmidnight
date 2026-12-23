-- The quest collects 8x item 60291 "Tkashi Fetish", handed out by creature 42736 "Lashtail
-- Hatchling" - and that creature, in this world DB, does nothing at all. The item is *not* loot:
-- it is created by a spell only the hatchling can plausibly cast.
-- [C] = client data through dev-tools/wowdb2, [L] = measured on this repository's live/slice world
-- DB, [G] = the guide the bots compile their route from.
-- The chain, end to end:
-- [C] item 58165 "Lashtail Raptor Egg Fragment" (ITEM_CLASS_QUEST, Stackable 1, no charges) has
-- exactly one effect: ItemEffect SpellID 79648, TriggerType 0 (on use). 79648 is named
-- "A Lashtail Hatchling: Summon Questgiver Hatchling" (SpellName 79648) and its only
-- SpellEffect row is `Effect 28` (SPELL_EFFECT_SUMMON), `EffectMiscValue1` 42736,
-- `EffectMiscValue2` 2882 (SummonProperties), `ImplicitTarget1` 50 (TARGET_DEST_CASTER_LEFT)
-- - i.e. it summons NPC 42736 at the user's feet.
-- [L] world.creature_template 42736 "Lashtail Hatchling" exists (VerifiedBuild 69497, the current
-- client) with `AIName` '' and `ScriptName` '' - no AI, so no smart_scripts row could have run
-- for it even if one existed. world.smart_scripts, world.creature_template_spell and
-- world.spell_script_names name 42736 / 79648 / 82324 / 79714 nowhere (0 rows, [L]); TDB ships
-- nothing either. A grep of the core finds no Lashtail Hatchling code (the only hits are the
-- unused enum DBCEnums.h SUMMON_PROP_TYPE_LASHTAIL and a comment in BotQuestMgr.cpp).
-- The item the objective wants is created by exactly one spell, and only on the summoner:
-- [C] SpellEffect, `Effect 24` (SPELL_EFFECT_CREATE_ITEM), `EffectItemType` 60291:
-- 82324 "A Lashtail Hatchling: Create Fetish (A)" - an (A)lliance/Horde twin pair
-- 79714 "A Lashtail Hatchling: Create Fetish (H)" - creates 58171 "Zuuldaian Fetish" instead
-- Both target `ImplicitTarget1` 92 (TARGET_UNIT_SUMMONER, SharedDefines.h:3051), and their
-- effect-0 value is 1, so one cast puts *one* item in the *summoner's* bags:
-- Spell::DoCreateItem refuses any target that is not a player (SpellEffects.cpp:1373-1377) and
-- `num_to_add = clamp(GetEffectValueAsInt(), 1, GetMaxStackSize())`; 60291's Unique(8) is what
-- caps a full dig at the quest's own 8.
-- [L] world.quest_objectives: 266926 | 26746 | Type 1 (ITEM) | ObjectID 60291 | Amount 8, and
-- quest 26746 hands the bot its tool at accept (quest_template.StartItem 58165 +
-- quest_template_addon.ProvidedItemCount 1, so Player::GiveQuestSourceItem fills the bag).
-- [L] A 34-column information_schema sweep of every (table, column) in `world` that can name an
-- item returns exactly one row for 60291 - the objective above. No loot table, vendor,
-- quest-reward or gameobject names it.
-- [G] ZygorGuidesViewer/Guides-Retail/.../ZygorLevelingAllianceCATA.lua, Northern Stranglethorn:
-- the route accepts 26746 at step 59, uses the egg fragment at step 61 ("use 58165") and
-- collects 60291 at that same step, turns in at step 81. The guide names no creature and no
-- object for the item - the egg fragment *is* the whole mechanic.
-- What this file adds, and why in this shape:
-- What is deliberately *not* here:
-- * no `creature_loot_template` / `gameobject_loot_template` row for 60291 (or 58171): the item
-- is not a drop anywhere in the client's own data, so a loot row would be invented content.
-- * no spawn for 42736: it is a summon-only helper (no `creature` row names it), which is how the
-- chain in front of this one (quests 26317..26334 / 26738..26748) already works.
-- * the rest of the hatchling's scripted repertoire (its dig visual "A Lashtail Hatchling: Dig
-- Visual" 79706, "Approach Buried Fetish" 82323, the murloc-eating and skull-carrying spells of
-- the other quests in the chain) is not restored - those are cosmetic/other-quest gaps, the
-- fetish *credit* is this file's subject.
-- * one cast per summon, not a dig loop: the controller uses the egg again while the ITEM
-- objective is incomplete (BotQuestMgr::TryUseQuestItemOnObjective's self-use path), exactly as

DELETE FROM `conditions` WHERE `SourceTypeOrReferenceId`=22 AND `SourceEntry`=42736 AND `SourceGroup` IN (1, 2);
INSERT INTO `conditions` (`SourceTypeOrReferenceId`, `SourceGroup`, `SourceEntry`, `SourceId`, `ElseGroup`, `ConditionTypeOrReference`, `ConditionTarget`, `ConditionValue1`, `ConditionValue2`, `ConditionValue3`, `ConditionStringValue1`, `Comment`) VALUES
(22, 1, 42736, 0, 0, 9, 0, 26746, 0, 0, '', 'Lashtail Hatchling (42736) event 0: only for a summoner on quest 26746 (Tkashi Fetish 60291)'),
(22, 2, 42736, 0, 0, 9, 0, 26325, 0, 0, '', 'Lashtail Hatchling (42736) event 1: only for a summoner on quest 26325 (Zuuldaian Fetish 58171)');

DELETE FROM `smart_scripts` WHERE `entryorguid`=42736 AND `source_type`=0;
INSERT INTO `smart_scripts` (`entryorguid`, `source_type`, `id`, `link`, `event_type`, `action_type`, `action_param1`, `target_type`, `comment`) VALUES
(42736, 0, 0, 0, 54, 11, 82324, 23, 'Lashtail Hatchling - On summoned by the egg fragment - create Tkashi Fetish (60291) for the summoner (quest 26746, objective 266926)'),
(42736, 0, 1, 0, 54, 11, 79714, 23, 'Lashtail Hatchling - On summoned by the egg fragment - create Zuuldaian Fetish (58171) for the summoner (quest 26325, the Horde twin of 26746)');
