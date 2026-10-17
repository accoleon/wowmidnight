strategy native
spec 581
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 12 step(s), 2 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 183752 Disrupt
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role(tank)` is the same test the deleted switch used.
when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(183752) and self_level >= 19 and ready(183752) and victim and in_combat and interruptible_caster -> cast 183752 victim
# step 1: 198589 Blur
when knows(198589) and self_level >= 18 and ready(198589) and in_combat and self_hp_pct <= 35 -> cast 198589 self
# step 2: 187827 Metamorphosis
when knows(187827) and self_level >= 20 and ready(187827) and in_combat and not own_aura_up(187827) and not weapon_imbued(187827) and not poison_class_up(187827) and not heal_not_needed(187827) and not dot_still_running(187827) -> cast 187827
# step 3: 204157 Throw Glaive
when knows(204157) and self_level >= 10 and ready(204157) and in_combat and not own_aura_up(204157) and not weapon_imbued(204157) and not poison_class_up(204157) and not heal_not_needed(204157) and not dot_still_running(204157) -> cast 204157
# step 4: 203782 Shear
when knows(203782) and self_level >= 10 and ready(203782) and in_combat and not own_aura_up(203782) and not weapon_imbued(203782) and not poison_class_up(203782) and not heal_not_needed(203782) and not dot_still_running(203782) -> cast 203782
# step 5: 228477 Soul Cleave
when knows(228477) and self_level >= 10 and ready(228477) and in_combat and not own_aura_up(228477) and not weapon_imbued(228477) and not poison_class_up(228477) and not heal_not_needed(228477) and not dot_still_running(228477) -> cast 228477
# step 6: 207407 Soul Carver
when knows(207407) and self_level >= 10 and ready(207407) and in_combat and not own_aura_up(207407) and not weapon_imbued(207407) and not poison_class_up(207407) and not heal_not_needed(207407) and not dot_still_running(207407) -> cast 207407
# step 7: 390163 Sigil of Spite
when knows(390163) and self_level >= 10 and ready(390163) and in_combat and not own_aura_up(390163) and not weapon_imbued(390163) and not poison_class_up(390163) and not heal_not_needed(390163) and not dot_still_running(390163) -> cast 390163
# step 8: 204596 Sigil of Flame
when knows(204596) and self_level >= 10 and ready(204596) and in_combat and not own_aura_up(204596) and not weapon_imbued(204596) and not poison_class_up(204596) and not heal_not_needed(204596) and not dot_still_running(204596) -> cast 204596
# step 9: 258920 Immolation Aura
when knows(258920) and self_level >= 11 and ready(258920) and in_combat and not own_aura_up(258920) and not weapon_imbued(258920) and not poison_class_up(258920) and not heal_not_needed(258920) and not dot_still_running(258920) -> cast 258920
# step 10: 247454 Spirit Bomb
when knows(247454) and self_level >= 10 and ready(247454) and in_combat and not own_aura_up(247454) and not weapon_imbued(247454) and not poison_class_up(247454) and not heal_not_needed(247454) and not dot_still_running(247454) -> cast 247454
# step 11: 263642 Fracture
when knows(263642) and self_level >= 10 and ready(263642) and in_combat and not own_aura_up(263642) and not weapon_imbued(263642) and not poison_class_up(263642) and not heal_not_needed(263642) and not dot_still_running(263642) -> cast 263642
