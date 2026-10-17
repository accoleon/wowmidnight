strategy native
spec 100013
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 5 step(s), 0 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 357208 Fire Breath
when knows(357208) and self_level >= 1 and ready(357208) and in_combat and not own_aura_up(357208) and not weapon_imbued(357208) and not poison_class_up(357208) and not heal_not_needed(357208) and not dot_still_running(357208) -> cast 357208
# step 1: 361469 Living Flame
when knows(361469) and self_level >= 1 and ready(361469) and in_combat and not own_aura_up(361469) and not weapon_imbued(361469) and not poison_class_up(361469) and not heal_not_needed(361469) and not dot_still_running(361469) -> cast 361469
# step 2: 357210 Deep Breath
when knows(357210) and self_level >= 1 and ready(357210) and in_combat and not own_aura_up(357210) and not weapon_imbued(357210) and not poison_class_up(357210) and not heal_not_needed(357210) and not dot_still_running(357210) -> cast 357210
# step 3: 356995 Disintegrate
when knows(356995) and self_level >= 1 and ready(356995) and in_combat and not own_aura_up(356995) and not weapon_imbued(356995) and not poison_class_up(356995) and not heal_not_needed(356995) and not dot_still_running(356995) -> cast 356995
# step 4: 362969 Azure Strike
when knows(362969) and self_level >= 1 and ready(362969) and in_combat and not own_aura_up(362969) and not weapon_imbued(362969) and not poison_class_up(362969) and not heal_not_needed(362969) and not dot_still_running(362969) -> cast 362969
