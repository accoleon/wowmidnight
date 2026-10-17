strategy native
spec 100011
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

# step 0: 1126 Mark of the Wild
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role(tank)` is the same test the deleted switch used.
when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(1126) and self_level >= 9 and ready(1126) and not has_aura(1126) -> cast 1126 self
# step 1: 22568 Ferocious Bite
when knows(22568) and self_level >= 7 and ready(22568) and in_combat and not own_aura_up(22568) and not weapon_imbued(22568) and not poison_class_up(22568) and not heal_not_needed(22568) and not dot_still_running(22568) -> cast 22568
# step 2: 5221 Shred
when knows(5221) and self_level >= 5 and ready(5221) and in_combat and not own_aura_up(5221) and not weapon_imbued(5221) and not poison_class_up(5221) and not heal_not_needed(5221) and not dot_still_running(5221) -> cast 5221
# step 3: 33917 Mangle
when knows(33917) and self_level >= 8 and ready(33917) and in_combat and not own_aura_up(33917) and not weapon_imbued(33917) and not poison_class_up(33917) and not heal_not_needed(33917) and not dot_still_running(33917) -> cast 33917
