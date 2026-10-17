strategy native
spec 100004
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 2 step(s), 0 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 315496 Slice and Dice
when knows(315496) and self_level >= 9 and ready(315496) and in_combat and not own_aura_up(315496) and not weapon_imbued(315496) and not poison_class_up(315496) and not heal_not_needed(315496) and not dot_still_running(315496) -> cast 315496
# step 1: 8676 Ambush
when knows(8676) and self_level >= 7 and ready(8676) and in_combat and not own_aura_up(8676) and not weapon_imbued(8676) and not poison_class_up(8676) and not heal_not_needed(8676) and not dot_still_running(8676) -> cast 8676
