strategy native
spec 62
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 12 step(s), 2 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 2139 Counterspell
when knows(2139) and self_level >= 7 and ready(2139) and victim and in_combat and interruptible_caster -> cast 2139 victim
# step 1: 45438 Ice Block
when knows(45438) and self_level >= 10 and ready(45438) and in_combat and self_hp_pct <= 25 -> cast 45438 self
# step 2: 1459 Arcane Intellect
when knows(1459) and self_level >= 8 and ready(1459) and in_combat and not own_aura_up(1459) and not weapon_imbued(1459) and not poison_class_up(1459) and not heal_not_needed(1459) and not dot_still_running(1459) -> cast 1459
# step 3: 44425 Arcane Barrage
when knows(44425) and self_level >= 11 and ready(44425) and in_combat and not own_aura_up(44425) and not weapon_imbued(44425) and not poison_class_up(44425) and not heal_not_needed(44425) and not dot_still_running(44425) -> cast 44425
# step 4: 321507 Touch of the Magi
when knows(321507) and self_level >= 10 and ready(321507) and in_combat and not own_aura_up(321507) and not weapon_imbued(321507) and not poison_class_up(321507) and not heal_not_needed(321507) and not dot_still_running(321507) -> cast 321507
# step 5: 365350 Arcane Surge
when knows(365350) and self_level >= 10 and ready(365350) and in_combat and not own_aura_up(365350) and not weapon_imbued(365350) and not poison_class_up(365350) and not heal_not_needed(365350) and not dot_still_running(365350) -> cast 365350
# step 6: 5143 Arcane Missiles
when knows(5143) and self_level >= 13 and ready(5143) and in_combat and not own_aura_up(5143) and not weapon_imbued(5143) and not poison_class_up(5143) and not heal_not_needed(5143) and not dot_still_running(5143) -> cast 5143
# step 7: 153626 Arcane Orb
when knows(153626) and self_level >= 10 and ready(153626) and in_combat and not own_aura_up(153626) and not weapon_imbued(153626) and not poison_class_up(153626) and not heal_not_needed(153626) and not dot_still_running(153626) -> cast 153626
# step 8: 12051 Evocation
when knows(12051) and self_level >= 27 and ready(12051) and in_combat and not own_aura_up(12051) and not weapon_imbued(12051) and not poison_class_up(12051) and not heal_not_needed(12051) and not dot_still_running(12051) -> cast 12051
# step 9: 1295924 Prismatic Bolt
when knows(1295924) and self_level >= 10 and ready(1295924) and in_combat and not own_aura_up(1295924) and not weapon_imbued(1295924) and not poison_class_up(1295924) and not heal_not_needed(1295924) and not dot_still_running(1295924) -> cast 1295924
# step 10: 1449 Arcane Explosion
when knows(1449) and self_level >= 6 and ready(1449) and in_combat and not own_aura_up(1449) and not weapon_imbued(1449) and not poison_class_up(1449) and not heal_not_needed(1449) and not dot_still_running(1449) -> cast 1449
# step 11: 30451 Arcane Blast
when knows(30451) and self_level >= 10 and ready(30451) and in_combat and not own_aura_up(30451) and not weapon_imbued(30451) and not poison_class_up(30451) and not heal_not_needed(30451) and not dot_still_running(30451) -> cast 30451
