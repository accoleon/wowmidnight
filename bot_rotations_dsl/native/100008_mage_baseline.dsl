strategy native
spec 100008
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 4 step(s), 1 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 319836 Fire Blast
when knows(319836) and self_level >= 2 and ready(319836) and in_combat and not own_aura_up(319836) and not weapon_imbued(319836) and not poison_class_up(319836) and not heal_not_needed(319836) and not dot_still_running(319836) -> cast 319836
# step 1: 1459 Arcane Intellect
when knows(1459) and self_level >= 8 and ready(1459) and not has_aura(1459) -> cast 1459 self
# step 2: 116 Frostbolt
when knows(116) and self_level >= 1 and ready(116) and in_combat and not own_aura_up(116) and not weapon_imbued(116) and not poison_class_up(116) and not heal_not_needed(116) and not dot_still_running(116) -> cast 116
# step 3: 1449 Arcane Explosion
when knows(1449) and self_level >= 6 and ready(1449) and in_combat and not own_aura_up(1449) and not weapon_imbued(1449) and not poison_class_up(1449) and not heal_not_needed(1449) and not dot_still_running(1449) -> cast 1449
