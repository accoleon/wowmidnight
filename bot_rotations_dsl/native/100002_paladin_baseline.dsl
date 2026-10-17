strategy native
spec 100002
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 2 step(s), 0 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 35395 Crusader Strike
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role(tank)` is the same test the deleted switch used.
when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(35395) and self_level >= 1 and ready(35395) and in_combat and not own_aura_up(35395) and not weapon_imbued(35395) and not poison_class_up(35395) and not heal_not_needed(35395) and not dot_still_running(35395) -> cast 35395
# step 1: 53600 Shield of the Righteous
when knows(53600) and self_level >= 2 and ready(53600) and in_combat and not own_aura_up(53600) and not weapon_imbued(53600) and not poison_class_up(53600) and not heal_not_needed(53600) and not dot_still_running(53600) -> cast 53600
