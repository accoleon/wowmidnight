strategy native
spec 250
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

# step 0: 47528 Mind Freeze
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role(tank)` is the same test the deleted switch used.
when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(47528) and self_level >= 10 and ready(47528) and victim and in_combat and interruptible_caster -> cast 47528 victim
# step 1: 48792 Icebound Fortitude
when knows(48792) and self_level >= 38 and ready(48792) and in_combat and self_hp_pct <= 35 -> cast 48792 self
# step 2: 49998 Death Strike
when knows(49998) and self_level >= 10 and ready(49998) and in_combat and not own_aura_up(49998) and not weapon_imbued(49998) and not poison_class_up(49998) and not heal_not_needed(49998) and not dot_still_running(49998) -> cast 49998
# step 3: 49028 Dancing Rune Weapon
when knows(49028) and self_level >= 34 and ready(49028) and in_combat and not own_aura_up(49028) and not weapon_imbued(49028) and not poison_class_up(49028) and not heal_not_needed(49028) and not dot_still_running(49028) -> cast 49028
# step 4: 43265 Death and Decay
when knows(43265) and self_level >= 3 and ready(43265) and in_combat and not own_aura_up(43265) and not weapon_imbued(43265) and not poison_class_up(43265) and not heal_not_needed(43265) and not dot_still_running(43265) -> cast 43265
# step 5: 439843 Reaper's Mark
when knows(439843) and self_level >= 10 and ready(439843) and in_combat and not own_aura_up(439843) and not weapon_imbued(439843) and not poison_class_up(439843) and not heal_not_needed(439843) and not dot_still_running(439843) -> cast 439843
# step 6: 195182 Marrowrend
when knows(195182) and self_level >= 11 and ready(195182) and in_combat and not own_aura_up(195182) and not weapon_imbued(195182) and not poison_class_up(195182) and not heal_not_needed(195182) and not dot_still_running(195182) -> cast 195182
# step 7: 316239 Rune Strike
when knows(316239) and self_level >= 1 and ready(316239) and in_combat and not own_aura_up(316239) and not weapon_imbued(316239) and not poison_class_up(316239) and not heal_not_needed(316239) and not dot_still_running(316239) -> cast 316239
# step 8: 50842 Blood Boil
when knows(50842) and self_level >= 17 and ready(50842) and in_combat and not own_aura_up(50842) and not weapon_imbued(50842) and not poison_class_up(50842) and not heal_not_needed(50842) and not dot_still_running(50842) -> cast 50842
# step 9: 1263824 Consumption
when knows(1263824) and self_level >= 10 and ready(1263824) and in_combat and not own_aura_up(1263824) and not weapon_imbued(1263824) and not poison_class_up(1263824) and not heal_not_needed(1263824) and not dot_still_running(1263824) -> cast 1263824
# step 10: 195292 Death's Caress
when knows(195292) and self_level >= 23 and ready(195292) and in_combat and not own_aura_up(195292) and not weapon_imbued(195292) and not poison_class_up(195292) and not heal_not_needed(195292) and not dot_still_running(195292) -> cast 195292
