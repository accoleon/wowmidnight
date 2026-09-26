--
-- Player bots (local): ClassCodex-derived aura **stack-count** gates
-- (roadmap item 2, the "stack/proc gate" half).
--
-- `bot_rotation_condition` gained `self_aura_stacks` / `target_aura_stacks`
-- (schema + the idempotent information_schema ALTERs in
-- 2026_09_25_00_characters_bot_rotation.sql; read by
-- `BotRotationMgr::Load` and enforced in `BotRotationMgr::UpdateBot`), so the
-- codex steps that gate on "N stacks of {X}" can now be carried. This file is
-- the first reviewed row that needs one.
--
-- Scoped to the spells this file owns, idempotent (DELETE + INSERT), re-applied
-- by the worldserver updater and by tools/rotation-compiler/import-rotations.sh.
-- That script owns only the generated interrupt/defensive rows
-- (rotations_utility.sql), the base file owns the Fury + shadow rows and
-- 2026_09_25_04 owns the cleave/demon-form rows, so none of them is disturbed
-- here.
--
-- Frost mage, Ice Lance (30455), from the ClassCodex frost mage **single-target**
-- list (client/_retail_/Interface/AddOns/ClassCodex/Data/db_icyveins.lua:6122):
--     "Cast {30455} if you have 2 stacks of {112965}."
--
-- The gate is on aura **44544**, not on the 112965 the prose names:
-- 112965 is a *passive* (`spell_mage.cpp:726-758`,
-- `spell_mage_fingers_of_frost`) and a passive is not an applied aura, so
-- `self_aura = 112965` would never pass. The draft still names the passive (it
-- carries the review note "stack aura 112965 is a passive id; the aura it applies
-- is the real gate" -- see build/rotation/classcodex_conditions_draft.sql), so the
-- substitution is exactly the reviewer's step.
-- Its two proc handlers cast the aura instead: `SPELL_MAGE_FINGERS_OF_FROST`
-- is 44544 (`spell_mage.cpp:67`), applied by `spell_mage_fingers_of_frost::
-- Trigger` at `spell_mage.cpp:748` on a Frostbolt or Frozen Orb proc.
--
-- `target_type` stays 1 (the current victim), not the 2 the draft carries: the
-- compiler forces a self target on any self-aura gate (its documented convention,
-- which suits self buffs), but Ice Lance is a damage spell cast at the victim.
--
-- The stack count is real, not a charge count: `SpellAuraOptions` for 44544 has
-- CumulativeAura 2 / ProcCharges 0 (read from data/dbc/enUS/SpellAuraOptions.db2
-- with the rotation compiler's own DB2 reader; the same read gives 4 for Arcane
-- Charge 36032), so `SpellInfo::StackAmount` is 2, `Aura::IsUsingStacks()` is true
-- and `Aura::GetStackAmount()` reaches 2 -- one stack per proc, up to
-- `CalcMaxStackAmount()`, through `Unit::_TryStackingOrRefreshingExistingAura`
-- (`Unit.cpp:3403`). Ice Lance is the spender of those stacks; without the gate
-- the step was used whenever it was ready.
--
-- This is deliberately the *only* row of this kind added here. Glacial Spike
-- (199786, "at 5 Icicles") and "at 12 or more stacks of Freezing" are the other
-- two stack steps in the codex, and both would be **dead data** on this build:
-- there is no Icicles / Freezing code in this tree at all (`grep -n
-- 'Icicle\|Glacial\|Freezing' src/server/scripts/Spells/spell_mage.cpp` finds
-- nothing; no 1240497, no Freezing aura is applied anywhere), so neither the
-- aura nor the ability can be produced here.
--
-- Known limit, recorded rather than papered over: aura 44544 comes from the
-- passive 112965, and 112965 is not in spec 64's compiled step list
-- (build/rotation/rotations.sql has 9 frost mage steps, none of them the
-- passive), while `BotRotationMgr::EnsureSpellsKnown` learns exactly the
-- rotation's steps (passives included, as proc providers) and no bot-side code
-- sets a specialization (`SetSpecs`/`SetSpecialization` appears nowhere under
-- src/server/game/Bots). So the bot does not learn the proc provider: the row is
-- correct and becomes live as soon as it is carried into the list (the other half
-- roadmap item 2 names) -- until then the gate holds Ice Lance closed on a bot.

DELETE FROM `bot_rotation_condition`
  WHERE `spec_id` = 64 AND `spell_id` IN (30455);
INSERT INTO `bot_rotation_condition`
  (`spec_id`, `spell_id`, `target_type`, `min_targets`, `max_targets`, `self_aura`, `self_aura_stacks`,
   `self_aura_missing`, `target_aura`, `target_aura_missing`, `target_hp_max`, `target_hp_min`,
   `self_hp_max`, `self_hp_min`, `min_power`, `max_power`, `in_combat`) VALUES
  -- "Cast {30455} if you have 2 stacks of {112965}." -- 44544 is the aura the
  -- 112965 passive applies, and it carries 2 stacks.
  (64, 30455, 1, 0, 255, 44544, 2, 0, 0, 0, 100, 0, 100, 0, 0, 0, 1);
