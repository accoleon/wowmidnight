strategy native
spec 100005
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_priest.dsl

# step 0: 21562 Power Word: Fortitude
when knows(21562) and self_level >= 6 and ready(21562) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(21562)) -> cast 21562 self
# step 1: 585 Smite
when knows(585) and self_level >= 1 and ready(585) and in_combat and not own_aura_up(585) and not weapon_imbued(585) and not poison_class_up(585) and not heal_not_needed(585) and not dot_still_running(585) -> cast 585
