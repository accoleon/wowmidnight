strategy native
spec 100002
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_paladin.dsl

# step 0: 35395 Crusader Strike
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(35395) and self_level >= 1 and ready(35395) and in_combat and not own_aura_up(35395) and not weapon_imbued(35395) and not poison_class_up(35395) and not heal_not_needed(35395) and not dot_still_running(35395) -> cast 35395
# step 1: 53600 Shield of the Righteous
when knows(53600) and self_level >= 2 and ready(53600) and in_combat and not own_aura_up(53600) and not weapon_imbued(53600) and not poison_class_up(53600) and not heal_not_needed(53600) and not dot_still_running(53600) -> cast 53600
