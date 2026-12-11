strategy native
spec 100010
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_monk.dsl

# step 0: 100784 Blackout Kick
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(100784) and self_level >= 2 and ready(100784) and in_combat and not own_aura_up(100784) and not weapon_imbued(100784) and not poison_class_up(100784) and not heal_not_needed(100784) and not dot_still_running(100784) -> cast 100784
# step 1: 100780 Tiger Palm
when knows(100780) and self_level >= 1 and ready(100780) and in_combat and not own_aura_up(100780) and not weapon_imbued(100780) and not poison_class_up(100780) and not heal_not_needed(100780) and not dot_still_running(100780) -> cast 100780
