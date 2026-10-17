strategy native
spec 64
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 10 step(s), 5 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 2139 Counterspell
when knows(2139) and self_level >= 7 and ready(2139) and victim and in_combat and interruptible_caster -> cast 2139 victim
# step 1: 45438 Ice Block
when knows(45438) and self_level >= 10 and ready(45438) and in_combat and self_hp_pct <= 25 -> cast 45438 self
# step 2: 30455 Ice Lance
when knows(30455) and self_level >= 10 and ready(30455) and victim and in_combat and has_aura(44544) and aura_stacks(44544) >= 2 -> cast 30455 victim
# step 3: 1459 Arcane Intellect
when knows(1459) and self_level >= 8 and ready(1459) and in_combat and not own_aura_up(1459) and not weapon_imbued(1459) and not poison_class_up(1459) and not heal_not_needed(1459) and not dot_still_running(1459) -> cast 1459
# step 4: 205021 Ray of Frost
when knows(205021) and self_level >= 10 and ready(205021) and in_combat and not own_aura_up(205021) and not weapon_imbued(205021) and not poison_class_up(205021) and not heal_not_needed(205021) and not dot_still_running(205021) -> cast 205021
# step 5: 84714 Frozen Orb
when knows(84714) and self_level >= 10 and ready(84714) and in_combat and not own_aura_up(84714) and not weapon_imbued(84714) and not poison_class_up(84714) and not heal_not_needed(84714) and not dot_still_running(84714) -> cast 84714
# step 6: 190356 Blizzard
when knows(190356) and self_level >= 12 and ready(190356) and victim and in_combat and target_enemies_within(10) >= 2 -> cast 190356 victim
# step 7: 199786 Glacial Spike
when knows(199786) and self_level >= 10 and ready(199786) and victim and in_combat and has_aura(1222865) -> cast 199786 victim
# step 8: 116 Frostbolt
when knows(116) and self_level >= 1 and ready(116) and in_combat and not own_aura_up(116) and not weapon_imbued(116) and not poison_class_up(116) and not heal_not_needed(116) and not dot_still_running(116) -> cast 116
# step 9: 44614 Flurry
when knows(44614) and self_level >= 19 and ready(44614) and in_combat and not own_aura_up(44614) and not weapon_imbued(44614) and not poison_class_up(44614) and not heal_not_needed(44614) and not dot_still_running(44614) -> cast 44614
