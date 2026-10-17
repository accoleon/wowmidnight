strategy native
spec 73
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 14 step(s), 2 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 6552 Pummel
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role(tank)` is the same test the deleted switch used.
when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(6552) and self_level >= 7 and ready(6552) and victim and in_combat and interruptible_caster -> cast 6552 victim
# step 1: 184364 Enraged Regeneration
when knows(184364) and self_level >= 10 and ready(184364) and in_combat and self_hp_pct <= 35 -> cast 184364 self
# step 2: 6673 Battle Shout
when knows(6673) and self_level >= 10 and ready(6673) and in_combat and not own_aura_up(6673) and not weapon_imbued(6673) and not poison_class_up(6673) and not heal_not_needed(6673) and not dot_still_running(6673) -> cast 6673
# step 3: 107574 Avatar
when knows(107574) and self_level >= 10 and ready(107574) and in_combat and not own_aura_up(107574) and not weapon_imbued(107574) and not poison_class_up(107574) and not heal_not_needed(107574) and not dot_still_running(107574) -> cast 107574
# step 4: 228920 Ravager
when knows(228920) and self_level >= 10 and ready(228920) and in_combat and not own_aura_up(228920) and not weapon_imbued(228920) and not poison_class_up(228920) and not heal_not_needed(228920) and not dot_still_running(228920) -> cast 228920
# step 5: 436358 Demolish
when knows(436358) and self_level >= 10 and ready(436358) and in_combat and not own_aura_up(436358) and not weapon_imbued(436358) and not poison_class_up(436358) and not heal_not_needed(436358) and not dot_still_running(436358) -> cast 436358
# step 6: 435222 Thunder Blast
when knows(435222) and self_level >= 10 and ready(435222) and in_combat and not own_aura_up(435222) and not weapon_imbued(435222) and not poison_class_up(435222) and not heal_not_needed(435222) and not dot_still_running(435222) -> cast 435222
# step 7: 23922 Shield Slam
when knows(23922) and self_level >= 3 and ready(23922) and in_combat and not own_aura_up(23922) and not weapon_imbued(23922) and not poison_class_up(23922) and not heal_not_needed(23922) and not dot_still_running(23922) -> cast 23922
# step 8: 6343 Thunder Clap
when knows(6343) and self_level >= 10 and ready(6343) and in_combat and not own_aura_up(6343) and not weapon_imbued(6343) and not poison_class_up(6343) and not heal_not_needed(6343) and not dot_still_running(6343) -> cast 6343
# step 9: 6572 Revenge
when knows(6572) and self_level >= 10 and ready(6572) and in_combat and not own_aura_up(6572) and not weapon_imbued(6572) and not poison_class_up(6572) and not heal_not_needed(6572) and not dot_still_running(6572) -> cast 6572
# step 10: 385952 Shield Charge
when knows(385952) and self_level >= 10 and ready(385952) and in_combat and not own_aura_up(385952) and not weapon_imbued(385952) and not poison_class_up(385952) and not heal_not_needed(385952) and not dot_still_running(385952) -> cast 385952
# step 11: 163201 Execute
when knows(163201) and self_level >= 10 and ready(163201) and in_combat and not own_aura_up(163201) and not weapon_imbued(163201) and not poison_class_up(163201) and not heal_not_needed(163201) and not dot_still_running(163201) -> cast 163201
# step 12: 20243 Devastate
when knows(20243) and self_level >= 10 and ready(20243) and in_combat and not own_aura_up(20243) and not weapon_imbued(20243) and not poison_class_up(20243) and not heal_not_needed(20243) and not dot_still_running(20243) -> cast 20243
# step 13: 57755 Heroic Throw
when knows(57755) and self_level >= 10 and ready(57755) and in_combat and not own_aura_up(57755) and not weapon_imbued(57755) and not poison_class_up(57755) and not heal_not_needed(57755) and not dot_still_running(57755) -> cast 57755
