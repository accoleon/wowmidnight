strategy native
spec 269
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 16 step(s), 2 condition row(s)) by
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
# step 3: 392983 Strike of the Windlord
when knows(392983) and self_level >= 10 and ready(392983) and in_combat and not own_aura_up(392983) and not weapon_imbued(392983) and not poison_class_up(392983) and not heal_not_needed(392983) and not dot_still_running(392983) -> cast 392983
# step 4: 443028 Celestial Conduit
when knows(443028) and self_level >= 10 and ready(443028) and in_combat and not own_aura_up(443028) and not weapon_imbued(443028) and not poison_class_up(443028) and not heal_not_needed(443028) and not dot_still_running(443028) -> cast 443028
# step 5: 1249625 Zenith
when knows(1249625) and self_level >= 10 and ready(1249625) and in_combat and not own_aura_up(1249625) and not weapon_imbued(1249625) and not poison_class_up(1249625) and not heal_not_needed(1249625) and not dot_still_running(1249625) -> cast 1249625
# step 6: 101545 Flying Serpent Kick
when knows(101545) and self_level >= 21 and ready(101545) and in_combat and not own_aura_up(101545) and not weapon_imbued(101545) and not poison_class_up(101545) and not heal_not_needed(101545) and not dot_still_running(101545) -> cast 101545
# step 7: 101546 Spinning Crane Kick
when knows(101546) and self_level >= 10 and ready(101546) and in_combat and not own_aura_up(101546) and not weapon_imbued(101546) and not poison_class_up(101546) and not heal_not_needed(101546) and not dot_still_running(101546) -> cast 101546
# step 8: 107428 Rising Sun Kick
when knows(107428) and self_level >= 10 and ready(107428) and in_combat and not own_aura_up(107428) and not weapon_imbued(107428) and not poison_class_up(107428) and not heal_not_needed(107428) and not dot_still_running(107428) -> cast 107428
# step 9: 100780 Tiger Palm
when knows(100780) and self_level >= 1 and ready(100780) and in_combat and not own_aura_up(100780) and not weapon_imbued(100780) and not poison_class_up(100780) and not heal_not_needed(100780) and not dot_still_running(100780) -> cast 100780
# step 10: 117952 Crackling Jade Lightning
when knows(117952) and self_level >= 10 and ready(117952) and in_combat and not own_aura_up(117952) and not weapon_imbued(117952) and not poison_class_up(117952) and not heal_not_needed(117952) and not dot_still_running(117952) -> cast 117952
# step 11: 152175 Whirling Dragon Punch
when knows(152175) and self_level >= 10 and ready(152175) and in_combat and not own_aura_up(152175) and not weapon_imbued(152175) and not poison_class_up(152175) and not heal_not_needed(152175) and not dot_still_running(152175) -> cast 152175
# step 12: 113656 Fists of Fury
when knows(113656) and self_level >= 12 and ready(113656) and in_combat and not own_aura_up(113656) and not weapon_imbued(113656) and not poison_class_up(113656) and not heal_not_needed(113656) and not dot_still_running(113656) -> cast 113656
# step 13: 100784 Blackout Kick
when knows(100784) and self_level >= 2 and ready(100784) and in_combat and not own_aura_up(100784) and not weapon_imbued(100784) and not poison_class_up(100784) and not heal_not_needed(100784) and not dot_still_running(100784) -> cast 100784
# step 14: 461404 Chi Burst
when knows(461404) and self_level >= 10 and ready(461404) and in_combat and not own_aura_up(461404) and not weapon_imbued(461404) and not poison_class_up(461404) and not heal_not_needed(461404) and not dot_still_running(461404) -> cast 461404
# step 15: 388193 Jadefire Stomp
when knows(388193) and self_level >= 10 and ready(388193) and in_combat and not own_aura_up(388193) and not weapon_imbued(388193) and not poison_class_up(388193) and not heal_not_needed(388193) and not dot_still_running(388193) -> cast 388193
