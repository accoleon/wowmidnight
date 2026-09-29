--
-- Player bots (local): the healer ladder for the two classes that had none -
-- mistweaver monk (270) and preservation evoker (1468) - completing roadmap item
-- 194.
--
-- Live 2026-09-29, second human-driven run (Gnomeregan): the fill seated **Nolen**
-- (level 20 monk) as the party's Healer and he took the spec
-- (`took specialization 'mistweaver' for its LFG role; primary specialization
-- brewmaster -> mistweaver.`) - and then healed nothing, for the whole run.
-- `bot_rotation` for 270 held only damage/utility steps
-- (`116705, 115203, 322109, 117952, 388193, 107428, 100784, 101546, 100780`) and
-- `bot_rotation_condition` had **no** `target_type = 3` row for 270 or 1468 at
-- all, so `BotRotationMgr`'s party-heal branch had nothing to evaluate: the
-- ladder was authored for priest/paladin/shaman/druid only.
--
-- The *steps* are injected by `tools/rotation-compiler/compile_rotations.py`
-- (HEALER_STEPS, extended in the same change); this file is the hand-authored
-- half - the band (`target_hp_max`) and the anti-overheal aura gate
-- (`target_aura_missing`) for each of them, in the shape of
-- `2026_09_27_00_characters_bot_rotation_healer.sql`. Every id below is verified
-- against this build with `dev-tools/wowdb2` (SpellName): 124682 Enveloping Mist,
-- 116670 Vivify, 366155 Reversion, 360995 Verdant Embrace.
--
-- Bands: the HoT is the cheap upkeep and goes on anyone meaningfully hurt (its
-- own aura is the gate, so it is never re-applied over itself), the direct heal
-- only when the HoT cannot keep up.
--
-- Idempotent, scoped to the (spec, spell) pairs this file owns, and re-applied by
-- the worldserver updater and by tools/rotation-compiler/import-rotations.sh.
--
DELETE FROM `bot_rotation_condition`
  WHERE `target_type` = 3
    AND `spec_id` IN (270, 1468)
    AND `spell_id` IN (124682, 116670, 366155, 360995);
INSERT INTO `bot_rotation_condition`
  (`spec_id`, `spell_id`, `target_type`, `min_targets`, `max_targets`,
   `self_aura`, `self_aura_missing`, `target_aura`, `target_aura_missing`,
   `target_hp_max`, `target_hp_min`, `self_hp_max`, `self_hp_min`,
   `min_power`, `max_power`, `target_casting`, `in_combat`) VALUES
  -- ---- Monk: Mistweaver (270) ----------------------------------------------
  -- Enveloping Mist: the big HoT, gated by its own aura (124682) so a member
  -- already wrapped is skipped rather than refreshed.
  (270, 124682, 3, 0, 255, 0, 0, 0, 124682,  70, 0, 100, 0, 0, 0, 0, 0),
  -- Vivify: the direct heal, for whoever is in real danger.
  (270, 116670, 3, 0, 255, 0, 0, 0,      0,  60, 0, 100, 0, 0, 0, 0, 0),
  -- ---- Evoker: Preservation (1468) -----------------------------------------
  -- Reversion: the HoT, its own aura (366155) is the gate.
  (1468, 366155, 3, 0, 255, 0, 0, 0, 366155, 85, 0, 100, 0, 0, 0, 0, 0),
  -- Verdant Embrace: the direct heal, behind it.
  (1468, 360995, 3, 0, 255, 0, 0, 0,      0, 60, 0, 100, 0, 0, 0, 0, 0);
