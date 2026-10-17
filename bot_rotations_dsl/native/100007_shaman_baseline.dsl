strategy native
spec 100007
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 3 step(s), 1 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 73899 Primal Strike
when knows(73899) and self_level >= 2 and ready(73899) and in_combat and not own_aura_up(73899) and not weapon_imbued(73899) and not poison_class_up(73899) and not heal_not_needed(73899) and not dot_still_running(73899) -> cast 73899
# step 1: 188196 Lightning Bolt
when knows(188196) and self_level >= 1 and ready(188196) and in_combat and not own_aura_up(188196) and not weapon_imbued(188196) and not poison_class_up(188196) and not heal_not_needed(188196) and not dot_still_running(188196) -> cast 188196
# step 2: 192106 Lightning Shield
when knows(192106) and self_level >= 9 and ready(192106) and not has_aura(192106) -> cast 192106 self
