strategy native
spec 100003
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 1 step(s), 0 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 75 Auto Shot
when knows(75) and self_level >= 1 and ready(75) and in_combat and not own_aura_up(75) and not weapon_imbued(75) and not poison_class_up(75) and not heal_not_needed(75) and not dot_still_running(75) -> cast 75
