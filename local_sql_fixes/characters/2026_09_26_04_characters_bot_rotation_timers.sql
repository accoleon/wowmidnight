--
-- Player bots (local): ClassCodex-derived aura **timer** gates
-- (roadmap item 2, the "timer gate" half).
--
-- `bot_rotation_condition` gained `self_aura_remaining_max_ms` /
-- `target_aura_remaining_max_ms` (schema + the idempotent information_schema
-- ALTERs in 2026_09_25_00_characters_bot_rotation.sql; read by
-- `BotRotationMgr::Load` and enforced in `BotRotationMgr::UpdateBot`), so the
-- codex steps whose gate is an aura *window* - "Cast {470057} when {188389} has 6
-- seconds or less remaining" - can now be carried. This file is the first
-- reviewed row of that kind, plus the applier row the pair needs to be live.
--
-- Scoped to the spells this file owns, idempotent (DELETE + INSERT), re-applied
-- by the worldserver updater and by tools/rotation-compiler/import-rotations.sh.
-- That script owns only the generated interrupt/defensive rows
-- (rotations_utility.sql), 2026_09_25_00 owns Fury + shadow, 2026_09_25_04 the
-- cleave/demon-form rows and 2026_09_26_00 the frost mage Ice Lance row, so none
-- of them is disturbed here.
--
-- Spec 263 (enhancement) - the only spec whose compiled SBA list contains 470057
-- (raw AssistedCombatStep root 73; the elemental root 61 does not ship it, even
-- though the codex's elemental single-target list is where the timer prose lives:
-- client/_retail_/Interface/AddOns/ClassCodex/Data/db_icyveins.lua:10180). Both
-- ids verified against this build: `lookup spell id 470057` -> "470057 - Voltaic
-- Blaze", `lookup spell id 188389` -> "188389 - Flame Shock".
--
-- 470057 Voltaic Blaze, timer row:
--   from the ClassCodex elemental single-target list,
--   "Cast {470057} when {188389} has 6 seconds or less remaining"
--   -> target_aura 188389, target_aura_remaining_max_ms 6000.
--   The gate is on Flame Shock (the DoT), NOT on 470057's own aura, and it is a
--   *window*: casting it on a fresh DoT wastes the button (live A/B: the
--   pre-change binary, which cannot read the timer column, cast 470057 one second
--   after Flame Shock landed; with the column it waits 13 s for the last 6 s).
--   It also needs the row below: in this build casting 470057 does NOT apply
--   Flame Shock. Its AuraScript sibling 470058 is the talent-gated damage aura,
--   and the server says so itself at startup:
--     Spell `470057` Effect `Index: EFFECT_0, Effect: SPELL_EFFECT_2` of script
--     `spell_sha_voltaic_blaze` did not match dbc effect data - handler bound to
--     hook `OnEffectHitTarget` of SpellScript won't be executed
--   (spell_shaman.cpp:3233 `spell_sha_voltaic_blaze`; its `ApplyFlameShock` is
--   registered at line 3261 on EFFECT_0 + SPELL_EFFECT_SCHOOL_DAMAGE, while the
--   client's effect 0 for 470057 is a DUMMY).
--
-- 470411 Flame Shock, applier row (the companion, not a timer row):
--   `lookup spell id 470411` -> "Flame Shock"; its effect is
--   SPELL_EFFECT_TRIGGER_SPELL (64) -> 188389, i.e. it is the button that puts
--   the DoT on the target (the SBA lists ship 470411, not 188389). The default
--   gate cannot see a triggered DoT (`IsPeriodicDamageSpell(470411)` is false, so
--   without a row Blizzard's step would be re-cast on every GCD once reachable),
--   hence `target_aura_missing` - the codex's "Keep one {188389} up".
--   Without this row nothing ever applies Flame Shock and the timer row above can
--   never open (live: the first evaluation is
--   "rotation spell 470057 withholds: 'X' has no aura 188389 to time").
--
-- Placement (tools/rotation-compiler/compile_rotations.py): both spells must sit
-- in front of the fillers or the walk never evaluates them (the timer gate is
-- only reached while everything above it fails), exactly the shadow SW:D lesson:
--     PRIORITY_OVERRIDES = {
--         263: [470057, 470411],   # enhancement: Voltaic Blaze (Flame Shock
--                                  # window) + the Flame Shock button it refreshes
--     }
--
DELETE FROM `bot_rotation_condition`
  WHERE `spec_id` = 263 AND `spell_id` IN (470057, 470411);
INSERT INTO `bot_rotation_condition`
  (`spec_id`, `spell_id`, `target_type`, `min_targets`, `max_targets`,
   `self_aura`, `self_aura_stacks`, `self_aura_remaining_max_ms`, `self_aura_missing`,
   `target_aura`, `target_aura_stacks`, `target_aura_remaining_max_ms`, `target_aura_missing`,
   `target_hp_max`, `target_hp_min`, `self_hp_max`, `self_hp_min`,
   `min_power`, `max_power`, `target_casting`, `in_combat`) VALUES
  -- "Cast {470057} when {188389} has 6 seconds or less remaining."
  (263, 470057, 1, 0, 255, 0, 0, 0, 0, 188389, 0, 6000, 0, 100, 0, 100, 0, 0, 0, 0, 1),
  -- "Keep one {188389} up." - the applier the pair cannot work without.
  (263, 470411, 1, 0, 255, 0, 0, 0, 0, 0, 0, 0, 188389, 100, 0, 100, 0, 0, 0, 0, 1);
