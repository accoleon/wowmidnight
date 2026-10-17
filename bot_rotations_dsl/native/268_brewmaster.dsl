strategy native
spec 268
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 11 step(s), 2 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 116705 Spear Hand Strike
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role(tank)` is the same test the deleted switch used.
when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(116705) and self_level >= 18 and ready(116705) and victim and in_combat and interruptible_caster -> cast 116705 victim
# step 1: 115203 Fortifying Brew
when knows(115203) and self_level >= 28 and ready(115203) and in_combat and self_hp_pct <= 35 -> cast 115203 self
# step 2: 322109 Touch of Death
when knows(322109) and self_level >= 10 and ready(322109) and in_combat and not own_aura_up(322109) and not weapon_imbued(322109) and not poison_class_up(322109) and not heal_not_needed(322109) and not dot_still_running(322109) -> cast 322109
# step 3: 205523 Blackout Kick
when knows(205523) and self_level >= 10 and ready(205523) and in_combat and not own_aura_up(205523) and not weapon_imbued(205523) and not poison_class_up(205523) and not heal_not_needed(205523) and not dot_still_running(205523) -> cast 205523
# step 4: 100780 Tiger Palm
when knows(100780) and self_level >= 1 and ready(100780) and in_combat and not own_aura_up(100780) and not weapon_imbued(100780) and not poison_class_up(100780) and not heal_not_needed(100780) and not dot_still_running(100780) -> cast 100780
# step 5: 121253 Keg Smash
when knows(121253) and self_level >= 10 and ready(121253) and in_combat and not own_aura_up(121253) and not weapon_imbued(121253) and not poison_class_up(121253) and not heal_not_needed(121253) and not dot_still_running(121253) -> cast 121253
# step 6: 123986 Chi Burst
when knows(123986) and self_level >= 10 and ready(123986) and in_combat and not own_aura_up(123986) and not weapon_imbued(123986) and not poison_class_up(123986) and not heal_not_needed(123986) and not dot_still_running(123986) -> cast 123986
# step 7: 115181 Breath of Fire
when knows(115181) and self_level >= 29 and ready(115181) and in_combat and not own_aura_up(115181) and not weapon_imbued(115181) and not poison_class_up(115181) and not heal_not_needed(115181) and not dot_still_running(115181) -> cast 115181
# step 8: 325153 Exploding Keg
when knows(325153) and self_level >= 10 and ready(325153) and in_combat and not own_aura_up(325153) and not weapon_imbued(325153) and not poison_class_up(325153) and not heal_not_needed(325153) and not dot_still_running(325153) -> cast 325153
# step 9: 116847 Rushing Jade Wind
when knows(116847) and self_level >= 10 and ready(116847) and in_combat and not own_aura_up(116847) and not weapon_imbued(116847) and not poison_class_up(116847) and not heal_not_needed(116847) and not dot_still_running(116847) -> cast 116847
# step 10: 322729 Spinning Crane Kick
when knows(322729) and self_level >= 10 and ready(322729) and in_combat and not own_aura_up(322729) and not weapon_imbued(322729) and not poison_class_up(322729) and not heal_not_needed(322729) and not dot_still_running(322729) -> cast 322729
