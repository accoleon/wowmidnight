strategy native
spec 252
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 13 step(s), 2 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 47528 Mind Freeze
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role(tank)` is the same test the deleted switch used.
when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(47528) and self_level >= 10 and ready(47528) and victim and in_combat and interruptible_caster -> cast 47528 victim
# step 1: 48792 Icebound Fortitude
when knows(48792) and self_level >= 38 and ready(48792) and in_combat and self_hp_pct <= 35 -> cast 48792 self
# step 2: 46585 Raise Dead
when knows(46585) and self_level >= 12 and ready(46585) and in_combat and not own_aura_up(46585) and not weapon_imbued(46585) and not poison_class_up(46585) and not heal_not_needed(46585) and not dot_still_running(46585) -> cast 46585
# step 3: 77575 Outbreak
when knows(77575) and self_level >= 10 and ready(77575) and in_combat and not own_aura_up(77575) and not weapon_imbued(77575) and not poison_class_up(77575) and not heal_not_needed(77575) and not dot_still_running(77575) -> cast 77575
# step 4: 42650 Army of the Dead
when knows(42650) and self_level >= 10 and ready(42650) and in_combat and not own_aura_up(42650) and not weapon_imbued(42650) and not poison_class_up(42650) and not heal_not_needed(42650) and not dot_still_running(42650) -> cast 42650
# step 5: 1233448 Dark Transformation
when knows(1233448) and self_level >= 32 and ready(1233448) and in_combat and not own_aura_up(1233448) and not weapon_imbued(1233448) and not poison_class_up(1233448) and not heal_not_needed(1233448) and not dot_still_running(1233448) -> cast 1233448
# step 6: 47541 Death Coil
when knows(47541) and self_level >= 2 and ready(47541) and in_combat and not own_aura_up(47541) and not weapon_imbued(47541) and not poison_class_up(47541) and not heal_not_needed(47541) and not dot_still_running(47541) -> cast 47541
# step 7: 207317 Epidemic
when knows(207317) and self_level >= 18 and ready(207317) and in_combat and not own_aura_up(207317) and not weapon_imbued(207317) and not poison_class_up(207317) and not heal_not_needed(207317) and not dot_still_running(207317) -> cast 207317
# step 8: 55090 Scourge Strike
when knows(55090) and self_level >= 11 and ready(55090) and in_combat and not own_aura_up(55090) and not weapon_imbued(55090) and not poison_class_up(55090) and not heal_not_needed(55090) and not dot_still_running(55090) -> cast 55090
# step 9: 343294 Soul Reaper
when knows(343294) and self_level >= 10 and ready(343294) and in_combat and not own_aura_up(343294) and not weapon_imbued(343294) and not poison_class_up(343294) and not heal_not_needed(343294) and not dot_still_running(343294) -> cast 343294
# step 10: 85948 Festering Strike
when knows(85948) and self_level >= 10 and ready(85948) and in_combat and not own_aura_up(85948) and not weapon_imbued(85948) and not poison_class_up(85948) and not heal_not_needed(85948) and not dot_still_running(85948) -> cast 85948
# step 11: 1247378 Putrefy
when knows(1247378) and self_level >= 10 and ready(1247378) and in_combat and not own_aura_up(1247378) and not weapon_imbued(1247378) and not poison_class_up(1247378) and not heal_not_needed(1247378) and not dot_still_running(1247378) -> cast 1247378
# step 12: 316239 Rune Strike
when knows(316239) and self_level >= 1 and ready(316239) and in_combat and not own_aura_up(316239) and not weapon_imbued(316239) and not poison_class_up(316239) and not heal_not_needed(316239) and not dot_still_running(316239) -> cast 316239
