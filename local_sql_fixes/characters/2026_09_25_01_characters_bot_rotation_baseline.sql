--
-- Player bots (local): pre-specialization ("baseline") rotation conditions.
--
-- Below level 10 a bot has no specialization, so `BotRotationMgr` uses the
-- class baseline rotation instead of a spec rotation. The ordered baseline
-- spell lists live in `characters.bot_rotation` under synthetic spec ids
-- (`100000 + class`, e.g. 100001 = warrior) and are compiled by
-- tools/rotation-compiler/compile_rotations.py from the class's auto-learned
-- abilities plus any low-level spells its initial specialization ships.
--
-- The compiled list is local data and is imported by
-- tools/rotation-compiler/import-rotations.sh; only this hand-authored
-- condition layer is committed. It gates the baseline self-buffs (so they are
-- refreshed once, out of combat, instead of recast every global cooldown) and
-- fixes the target type of the charge opener. Spells without a row fall back
-- to "positive -> self / otherwise -> current victim, in combat".
--
-- Idempotent: safe for the worldserver auto-updater to re-apply.

DELETE FROM `bot_rotation_condition` WHERE `spec_id` >= 100000;
INSERT INTO `bot_rotation_condition`
  (`spec_id`, `spell_id`, `target_type`, `min_targets`, `max_targets`, `self_aura`, `self_aura_missing`,
   `target_aura`, `target_aura_missing`, `target_hp_max`, `target_hp_min`, `self_hp_max`, `self_hp_min`,
   `min_power`, `max_power`, `in_combat`) VALUES
  -- Warrior: Charge is a gap closer aimed at the victim, not a self spell.
  (100001,    100, 1,   0, 255, 0,     0, 0, 0, 100, 0, 100, 0, 0, 0, 1),
  -- Priest: Power Word: Fortitude, apply once out of combat.
  (100005,  21562, 2,   0, 255, 0, 21562, 0, 0, 100, 0, 100, 0, 0, 0, 0),
  -- Shaman: Lightning Shield, apply once out of combat.
  (100007, 192106, 2,   0, 255, 0, 192106, 0, 0, 100, 0, 100, 0, 0, 0, 0),
  -- Mage: Arcane Intellect, apply once out of combat.
  (100008,   1459, 2,   0, 255, 0, 1459, 0, 0, 100, 0, 100, 0, 0, 0, 0),
  -- Druid: Mark of the Wild, apply once out of combat.
  (100011,   1126, 2,   0, 255, 0, 1126, 0, 0, 100, 0, 100, 0, 0, 0, 0);
