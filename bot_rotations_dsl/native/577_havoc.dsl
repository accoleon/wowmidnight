strategy native
spec 577
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 15 step(s), 4 condition row(s)) by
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
# step 2: 191427 Metamorphosis
when knows(191427) and self_level >= 20 and ready(191427) and in_combat and not own_aura_up(191427) and not weapon_imbued(191427) and not poison_class_up(191427) and not heal_not_needed(191427) and not dot_still_running(191427) -> cast 191427
# step 3: 210152 Death Sweep
when knows(210152) and self_level >= 10 and ready(210152) and victim and in_combat and has_aura(162264) and self_power >= 35 -> cast 210152 victim
# step 4: 188499 Blade Dance
when knows(188499) and self_level >= 14 and ready(188499) and in_combat and not own_aura_up(188499) and not weapon_imbued(188499) and not poison_class_up(188499) and not heal_not_needed(188499) and not dot_still_running(188499) -> cast 188499
# step 5: 201427 Annihilation
when knows(201427) and self_level >= 10 and ready(201427) and victim and in_combat and has_aura(162264) and self_power >= 40 -> cast 201427 victim
# step 6: 162794 Chaos Strike
when knows(162794) and self_level >= 10 and ready(162794) and in_combat and not own_aura_up(162794) and not weapon_imbued(162794) and not poison_class_up(162794) and not heal_not_needed(162794) and not dot_still_running(162794) -> cast 162794
# step 7: 185123 Throw Glaive
when knows(185123) and self_level >= 12 and ready(185123) and in_combat and not own_aura_up(185123) and not weapon_imbued(185123) and not poison_class_up(185123) and not heal_not_needed(185123) and not dot_still_running(185123) -> cast 185123
# step 8: 258920 Immolation Aura
when knows(258920) and self_level >= 11 and ready(258920) and in_combat and not own_aura_up(258920) and not weapon_imbued(258920) and not poison_class_up(258920) and not heal_not_needed(258920) and not dot_still_running(258920) -> cast 258920
# step 9: 258860 Essence Break
when knows(258860) and self_level >= 10 and ready(258860) and in_combat and not own_aura_up(258860) and not weapon_imbued(258860) and not poison_class_up(258860) and not heal_not_needed(258860) and not dot_still_running(258860) -> cast 258860
# step 10: 370965 The Hunt
when knows(370965) and self_level >= 48 and ready(370965) and in_combat and not own_aura_up(370965) and not weapon_imbued(370965) and not poison_class_up(370965) and not heal_not_needed(370965) and not dot_still_running(370965) -> cast 370965
# step 11: 198013 Eye Beam
when knows(198013) and self_level >= 11 and ready(198013) and in_combat and not own_aura_up(198013) and not weapon_imbued(198013) and not poison_class_up(198013) and not heal_not_needed(198013) and not dot_still_running(198013) -> cast 198013
# step 12: 198793 Vengeful Retreat
when knows(198793) and self_level >= 10 and ready(198793) and in_combat and not own_aura_up(198793) and not weapon_imbued(198793) and not poison_class_up(198793) and not heal_not_needed(198793) and not dot_still_running(198793) -> cast 198793
# step 13: 232893 Felblade
when knows(232893) and self_level >= 10 and ready(232893) and in_combat and not own_aura_up(232893) and not weapon_imbued(232893) and not poison_class_up(232893) and not heal_not_needed(232893) and not dot_still_running(232893) -> cast 232893
# step 14: 344865 Fel Rush
when knows(344865) and self_level >= 10 and ready(344865) and in_combat and not own_aura_up(344865) and not weapon_imbued(344865) and not poison_class_up(344865) and not heal_not_needed(344865) and not dot_still_running(344865) -> cast 344865
