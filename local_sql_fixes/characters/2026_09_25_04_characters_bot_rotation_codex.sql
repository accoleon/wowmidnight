--
-- Player bots (local): ClassCodex-derived rotation condition rows (roadmap item 2).
--
-- The compiled rotation (`bot_rotation`, Blizzard's Single Button Assistant data)
-- is an ordered list with **no** gates, and the SBA list is not situation-aware:
-- several specs list an AoE spell ahead of their single-target fillers, so the
-- engine's "cast the first step whose gates pass" walk used it on one mob
-- (frost mage Blizzard before Ice Lance/Frostbolt, frost death knight
-- Frostscythe, feral druid Swipe/Primal Wrath, devastation evoker Pyre,
-- assassination rogue Crimson Tempest).
--
-- The client's ClassCodex addon ships a **separate priority list per situation**
-- (the same data `tools/rotation-compiler/compile_classcodex.py` reads with
-- `--situation aoe`). A spell that the AoE list names and the single-target list
-- does not is AoE-only, so it gets a `min_targets` gate here. Threshold: the
-- prose's own number when it states one (Pyre: "on everything 3 targets or
-- above, switch to {356995} at 2 targets"), else the engine's default cleave
-- threshold 2 - the value the hand-authored Fury rows already use for Thunder
-- Clap / Whirlwind.
--
-- Scoped to the spells this file owns: the worldserver updater re-applies this
-- file when its content hash changes, and the generated rotations_utility.sql
-- owns the interrupt/defensive rows for the same specs.
-- Idempotent.

DELETE FROM `bot_rotation_condition`
  WHERE `spell_id` IN (1247227, 207230, 190356, 285381, 213764, 357211, 210152, 201427);
INSERT INTO `bot_rotation_condition`
  (`spec_id`, `spell_id`, `target_type`, `min_targets`, `max_targets`, `self_aura`, `self_aura_missing`,
   `target_aura`, `target_aura_missing`, `target_hp_max`, `target_hp_min`, `self_hp_max`, `self_hp_min`,
   `min_power`, `max_power`, `in_combat`) VALUES
  -- Assassination rogue: "Use {1247227} as your AoE builder to spread bleeds."
  (259, 1247227, 1,  2, 255, 0, 0, 0, 0, 100, 0, 100, 0, 0, 0, 1),
  -- Frost death knight: the codex AoE list's only builder; the single-target list
  -- names Empower Rune Weapon / Obliterate / Reaper's Mark / Remorseless Winter /
  -- Breath of Sindragosa / Pillar of Frost / Frostwyrm's Fury instead.
  (251,  207230, 1,  2, 255, 0, 0, 0, 0, 100, 0, 100, 0, 0, 0, 1),
  -- Frost mage: Blizzard is in the AoE list only; on one target it is a channel
  -- that does less than Ice Lance / Frostbolt (and it is ahead of both in the SBA
  -- order, so it was cast first every fight).
  ( 64,  190356, 1,  2, 255, 0, 0, 0, 0, 100, 0, 100, 0, 0, 0, 1),
  -- Feral druid: both are AoE builders ("{285381} with 5 Combo Points if it's not
  -- active", "{213764} to generate Combo Points and {1822} is applied to all
  -- targets").
  (103,  285381, 1,  2, 255, 0, 0, 0, 0, 100, 0, 100, 0, 0, 0, 1),
  (103,  213764, 1,  2, 255, 0, 0, 0, 0, 100, 0, 100, 0, 0, 0, 1),
  -- Devastation evoker: "{357211} on everything 3 targets or above, switch to
  -- {356995} at 2 targets".
  (1467, 357211, 1,  3, 255, 0, 0, 0, 0, 100, 0, 100, 0, 0, 0, 1),

  -- Havoc demon hunter: the two steps this file carries into the compiled list
  -- (see CLASSDEX_EXTRA_STEPS in tools/rotation-compiler/compile_rotations.py).
  -- The codex names them as the button the client swaps to in demon form
  -- ("Cast {210152} / {188499}", "Cast {201427} / {344862}"), and the base forms
  -- stay in the list behind them, so the gate is what keeps the upgraded button
  -- inside the form it belongs to.
  --
  -- The aura is **162264**, not the cast spell's own id: `spell_dh.cpp` declares
  -- `SPELL_DH_METAMORPHOSIS_TRANSFORM = 162264` and the 191427 dummy applies it.
  -- The first version gated on 191427 and the two steps never fired in demon form
  -- (live: `191427 Metamorphosis` cast, then Blade Dance / Chaos Strike refused
  -- with SPELL_FAILED_NO_POWER - the bot was in the form with nothing to spend
  -- its Fury on). With 162264 both are reached in the form, verified live.
  --
  -- The steps are also *power* gated: a demon form holding less Fury than the
  -- button costs can only fail the cast, and the value of the extra step is that
  -- it wins the priority slot when it can actually be paid for (the engine falls
  -- through to the base form in the same tick either way). Note the level-20 test
  -- DH's only Fury builders are Immolation Aura and Felblade - neither the SBA
  -- list nor the codex entry names Demon's Bite, so a havoc bot is Fury-starved
  -- by *data*, which is the next thing to look at for this spec.
  (577,  210152, 1,  0, 255, 162264, 0, 0, 0, 100, 0, 100, 0, 35, 0, 1),
  (577,  201427, 1,  0, 255, 162264, 0, 0, 0, 100, 0, 100, 0, 40, 0, 1);
