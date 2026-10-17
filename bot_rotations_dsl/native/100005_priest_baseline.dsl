strategy native
spec 100005
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 2 step(s), 1 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 21562 Power Word: Fortitude
when knows(21562) and self_level >= 6 and ready(21562) and not has_aura(21562) -> cast 21562 self
# step 1: 585 Smite
when knows(585) and self_level >= 1 and ready(585) and in_combat and not own_aura_up(585) and not weapon_imbued(585) and not poison_class_up(585) and not heal_not_needed(585) and not dot_still_running(585) -> cast 585
