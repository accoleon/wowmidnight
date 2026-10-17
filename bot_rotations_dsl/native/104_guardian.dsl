strategy native
spec 104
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

# step 0: 106839 Skull Bash
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role(tank)` is the same test the deleted switch used.
when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(106839) and self_level >= 26 and ready(106839) and victim and in_combat and interruptible_caster -> cast 106839 victim
# step 1: 22812 Barkskin
when knows(22812) and self_level >= 10 and ready(22812) and in_combat and self_hp_pct <= 35 -> cast 22812 self
# step 2: 1126 Mark of the Wild
when knows(1126) and self_level >= 9 and ready(1126) and in_combat and not own_aura_up(1126) and not weapon_imbued(1126) and not poison_class_up(1126) and not heal_not_needed(1126) and not dot_still_running(1126) -> cast 1126
# step 3: 5487 Bear Form
when knows(5487) and self_level >= 10 and ready(5487) and in_combat and not own_aura_up(5487) and not weapon_imbued(5487) and not poison_class_up(5487) and not heal_not_needed(5487) and not dot_still_running(5487) -> cast 5487
# step 4: 50334 Berserk
when knows(50334) and self_level >= 10 and ready(50334) and in_combat and not own_aura_up(50334) and not weapon_imbued(50334) and not poison_class_up(50334) and not heal_not_needed(50334) and not dot_still_running(50334) -> cast 50334
# step 5: 391528 Convoke the Spirits
when knows(391528) and self_level >= 48 and ready(391528) and in_combat and not own_aura_up(391528) and not weapon_imbued(391528) and not poison_class_up(391528) and not heal_not_needed(391528) and not dot_still_running(391528) -> cast 391528
# step 6: 77758 Thrash
when knows(77758) and self_level >= 11 and ready(77758) and in_combat and not own_aura_up(77758) and not weapon_imbued(77758) and not poison_class_up(77758) and not heal_not_needed(77758) and not dot_still_running(77758) -> cast 77758
# step 7: 204066 Lunar Beam
when knows(204066) and self_level >= 10 and ready(204066) and in_combat and not own_aura_up(204066) and not weapon_imbued(204066) and not poison_class_up(204066) and not heal_not_needed(204066) and not dot_still_running(204066) -> cast 204066
# step 8: 8921 Moonfire
when knows(8921) and self_level >= 10 and ready(8921) and in_combat and not own_aura_up(8921) and not weapon_imbued(8921) and not poison_class_up(8921) and not heal_not_needed(8921) and not dot_still_running(8921) -> cast 8921
# step 9: 33917 Mangle
when knows(33917) and self_level >= 8 and ready(33917) and in_combat and not own_aura_up(33917) and not weapon_imbued(33917) and not poison_class_up(33917) and not heal_not_needed(33917) and not dot_still_running(33917) -> cast 33917
# step 10: 6807 Maul
when knows(6807) and self_level >= 10 and ready(6807) and in_combat and not own_aura_up(6807) and not weapon_imbued(6807) and not poison_class_up(6807) and not heal_not_needed(6807) and not dot_still_running(6807) -> cast 6807
# step 11: 213764 Swipe
when knows(213764) and self_level >= 10 and ready(213764) and in_combat and not own_aura_up(213764) and not weapon_imbued(213764) and not poison_class_up(213764) and not heal_not_needed(213764) and not dot_still_running(213764) -> cast 213764
