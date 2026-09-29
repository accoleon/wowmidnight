--
-- Player bots (local): discipline's Penance is a *damage* button, not a
-- self-heal (roadmap item 194).
--
-- Live 2026-09-29, the first human-driven dungeon run (Gnomeregan, the party's
-- healer `Morlune`, level 37 discipline priest): `47540` was cast **24 times and
-- every one of them on `Morlune` himself** - never at an enemy, so the Atonement
-- engine (Penance's damage is what heals the party through Atonement) never ran
-- and the party got no healing out of it at all.
--
-- Why: the step has no `bot_rotation_condition` row, so the *default* gate
-- (`BotRotationMgr`, patch 0022) applies - and that gate reads a spell carrying a
-- heal effect as a self-heal. Penance is dual-mode in the client's own data
-- ("causing $<penancedamage> Holy damage to an enemy or $<penancehealing> healing
-- to an ally", `dev-tools/wowdb2` / 47540), and the bot's rotation wants the
-- damage mode. This row states the target kind (1 = the bot's current victim,
-- `BotRotationTarget::Enemy`) so the default no longer decides.
--
-- The party-side heal ladder is a different file: Power Word: Shield / Renew /
-- Flash Heal for discipline are authored in
-- `2026_09_27_00_characters_bot_rotation_healer.sql` (`target_type = 3`, the
-- `PartyMember` kind), whose *steps* are injected into the compiled list by
-- `tools/rotation-compiler/compile_rotations.py` (HEALER_STEPS).
--
-- Idempotent, scoped to the one (spec, spell) pair it owns, and re-applied by
-- the worldserver updater and by tools/rotation-compiler/import-rotations.sh.
--
DELETE FROM `bot_rotation_condition` WHERE `spec_id` = 256 AND `spell_id` = 47540;
INSERT INTO `bot_rotation_condition`
  (`spec_id`, `spell_id`, `target_type`, `min_targets`, `max_targets`,
   `self_aura`, `self_aura_missing`, `target_aura`, `target_aura_missing`,
   `target_hp_max`, `target_hp_min`, `self_hp_max`, `self_hp_min`,
   `min_power`, `max_power`, `target_casting`, `in_combat`) VALUES
  -- Priest: Discipline (256) - Penance at the enemy. No health band: it is a
  -- damage step, gated by its own cooldown like every other nuke in the list.
  (256, 47540, 1, 0, 255, 0, 0, 0, 0, 100, 0, 100, 0, 0, 0, 0, 1);
