strategy native
spec 100001
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_warrior.dsl

# step 0: 34428 Victory Rush
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(34428) and self_level >= 5 and ready(34428) and victim and in_combat and has_aura(32216) and self_hp_pct <= 90 -> cast 34428 victim
# step 1: 100 Charge
when knows(100) and self_level >= 2 and ready(100) and victim and in_combat -> cast 100 victim
# step 2: 23922 Shield Slam
when knows(23922) and self_level >= 3 and ready(23922) and in_combat and not own_aura_up(23922) and not weapon_imbued(23922) and not poison_class_up(23922) and not heal_not_needed(23922) and not dot_still_running(23922) -> cast 23922
# step 3: 1464 Slam
when knows(1464) and self_level >= 1 and ready(1464) and in_combat and not own_aura_up(1464) and not weapon_imbued(1464) and not poison_class_up(1464) and not heal_not_needed(1464) and not dot_still_running(1464) -> cast 1464
