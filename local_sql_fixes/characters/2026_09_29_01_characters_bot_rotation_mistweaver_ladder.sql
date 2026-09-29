--
-- Player bots (local): the mistweaver monk healer ladder's two remaining rungs
-- (roadmap item 194, from the Icy Veins *Mistweaver Monk Healing Easy Mode* 12.1
-- guidance the user supplied).
--
-- `2026_09_29_00` authored Enveloping Mist + Vivify for 270 (the tank-side heals);
-- this file adds the two the guide puts *ahead* of them in the spec's own usage:
--
--   * **Renewing Mist** (115151) - "Renewing Mist is Life ... cast this ability as
--     close to on cooldown as possible to ensure proper coverage on your group",
--     and it is what lets Vivify hit extra targets. On a bot "on cooldown" means
--     "on the next member who does not already carry it": the row's band is
--     near-full (95 %) and `target_aura_missing` is the spell's own aura, so the
--     picker walks the party instead of refreshing the same target.
--   * **Life Cocoon** (116849) - the emergency absorb, "used on the tank or
--     another target who is about to sustain a large amount of damage", so it
--     sits behind a tight band (35 %) exactly like the class's injected
--     defensive. It has its own cooldown, so the band is the only gate needed.
--
-- The *steps* come from `tools/rotation-compiler/compile_rotations.py`
-- (HEALER_STEPS[270]), where the order is emergency -> HoT upkeep -> heavy HoT ->
-- direct heal. Ids verified against this build (`dev-tools/wowdb2` SpellName):
-- 115151 Renewing Mist, 116849 Life Cocoon.
--
-- Idempotent, scoped to the (spec, spell) pairs this file owns, and re-applied by
-- the worldserver updater and by tools/rotation-compiler/import-rotations.sh.
--
DELETE FROM `bot_rotation_condition`
  WHERE `target_type` = 3 AND `spec_id` = 270 AND `spell_id` IN (115151, 116849);
INSERT INTO `bot_rotation_condition`
  (`spec_id`, `spell_id`, `target_type`, `min_targets`, `max_targets`,
   `self_aura`, `self_aura_missing`, `target_aura`, `target_aura_missing`,
   `target_hp_max`, `target_hp_min`, `self_hp_max`, `self_hp_min`,
   `min_power`, `max_power`, `target_casting`, `in_combat`) VALUES
  -- Monk: Mistweaver (270) - Life Cocoon on whoever is nearly dead (the tank,
  -- in practice: the picker prefers the party's tank when it needs the heal).
  (270, 116849, 3, 0, 255, 0, 0, 0, 0, 35, 0, 100, 0, 0, 0, 0, 0),
  -- Renewing Mist on the next member who does not carry it yet, up to near-full.
  (270, 115151, 3, 0, 255, 0, 0, 0, 115151, 95, 0, 100, 0, 0, 0, 0, 0);
