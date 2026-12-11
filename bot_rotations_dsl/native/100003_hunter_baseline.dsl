strategy native
spec 100003
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_hunter.dsl

# step 0: 75 Auto Shot
when knows(75) and self_level >= 1 and ready(75) and in_combat and not own_aura_up(75) and not weapon_imbued(75) and not poison_class_up(75) and not heal_not_needed(75) and not dot_still_running(75) -> cast 75
