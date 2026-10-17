strategy native
spec 100001
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 4 step(s), 2 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 34428 Victory Rush
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role(tank)` is the same test the deleted switch used.
when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(34428) and self_level >= 5 and ready(34428) and victim and in_combat and self_hp_pct <= 90 -> cast 34428 victim
# step 1: 100 Charge
when knows(100) and self_level >= 2 and ready(100) and victim and in_combat -> cast 100 victim
# step 2: 23922 Shield Slam
when knows(23922) and self_level >= 3 and ready(23922) and in_combat and not own_aura_up(23922) and not weapon_imbued(23922) and not poison_class_up(23922) and not heal_not_needed(23922) and not dot_still_running(23922) -> cast 23922
# step 3: 1464 Slam
when knows(1464) and self_level >= 1 and ready(1464) and in_combat and not own_aura_up(1464) and not weapon_imbued(1464) and not poison_class_up(1464) and not heal_not_needed(1464) and not dot_still_running(1464) -> cast 1464
