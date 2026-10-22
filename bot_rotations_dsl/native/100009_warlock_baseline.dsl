strategy native
spec 100009
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl

# out of combat: 688 Summon Imp when there is no pet
when knows(688) and self_level >= 3 and not in_combat and not is_moving and not movement_is_mounted and ready(688) and not has_pet -> cast 688

# step 0: 686 Shadow Bolt
when knows(686) and self_level >= 1 and ready(686) and in_combat and not own_aura_up(686) and not weapon_imbued(686) and not poison_class_up(686) and not heal_not_needed(686) and not dot_still_running(686) -> cast 686
