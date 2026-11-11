strategy voidspark
spec 252
comment Voidspark Apl_DeathKnight_Unholy (spec 252, class 6): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_DeathKnight_Unholy.cpp (spec 252, class 6) by
# `tools/voidspark-compiler --dsl --publish` (29 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_death_knight.dsl

# Raise Ally (battle rez)
when (knows(61999) and ready(61999)) and dead_member_priority(map_id) -> cast 61999 dead_member_priority(map_id)
# Icebound Fortitude (<=35%)
when ((in_combat and knows(48792)) and ready(48792)) and self_hp_pct <= 35 -> cast 48792
# AMS (incoming cast)
when ((in_combat and knows(48707)) and ready(48707)) and interruptible_caster -> cast 48707
# Lichborne
when (((in_combat and knows(49039)) and ready(49039)) and not has_aura(49039)) and self_hp_pct <= 60 -> cast 49039
# Death Strike (Dark Succor)
when (((victim and knows(49998)) and ready(49998)) and has_aura(178819)) and self_hp_pct <= 85 -> cast 49998 victim
# Death Strike (<=70% heal)
when (((victim and knows(49998)) and ready(49998)) and power(6) >= 45) and self_hp_pct <= 70 -> cast 49998 victim
# Raise Dead (ghoul)
when (knows(46584) and not has_pet) and ready(46584) -> cast 46584
# Mind Freeze (interrupt)
when (knows(47528) and ready(47528)) and kick_target(in_battleground or in_arena, 15) -> cast 47528 kick_target(in_battleground or in_arena, 15)
# Asphyxiate (interrupt fb)
when (((victim and knows(108194)) and ready(108194)) and not ready(47528)) and interruptible_caster -> cast 108194 interruptible
# Strangulate (silence fb)
when ((((victim and knows(47476)) and ready(47476)) and not ready(47528)) and not ready(108194)) and interruptible_caster -> cast 47476 interruptible
# Ghoul Leap (interrupt fb)
when (((((in_combat and has_pet) and not ready(47528)) and not ready(108194)) and not ready(47476)) and interruptible_caster) and interruptible_caster_guid == victim -> pet_cast 47482 interruptible
# Death Grip (peel)
when ((knows(49576) and ready(49576)) and interruptible_caster) and interruptible_caster_guid != victim -> cast 49576 interruptible
# Anti-Magic Zone (boss)
when ((victim and knows(51052)) and ready(51052)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast_at 51052 at self
# Army of the Dead
when ((victim and knows(42650)) and ready(42650)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 42650
# Apocalypse (4+ wounds)
when ((victim and knows(275699)) and ready(275699)) and aura_stacks(197147, victim) >= 4 -> cast 275699 victim
# Dark Transformation
when ((victim and has_pet) and knows(325554)) and ready(325554) -> cast 325554
# Unholy Assault
when ((victim and knows(207289)) and ready(207289)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 207289 victim
# Summon Gargoyle
when (victim and knows(49206)) and ready(49206) -> cast 49206 victim
# Outbreak (primary)
when (victim and knows(77575)) and (not target_aura(191587) or target_aura_remaining(191587) <= 4000) -> cast 77575 victim
# Outbreak (expand off-target)
when (in_combat and knows(77575)) and enemy_without_my_aura(191587, 30) -> cast 77575 enemy_without_my_aura(191587, 30)
# Death and Decay (3+ AoE)
when (((victim and knows(43265)) and ready(43265)) and (enemies_within(10) >= 3 or (aoe_preference and enemies_within(10) >= 2))) and victim_info -> cast_at 43265 at victim
# Death and Decay (3+ AoE)
when ((victim and knows(43265)) and ready(43265)) and (enemies_within(10) >= 3 or (aoe_preference and enemies_within(10) >= 2)) -> cast 43265
# Epidemic (3+ AoE)
when ((victim and knows(207317)) and power(6) >= 30) and (enemies_within(20) >= 3 or (aoe_preference and enemies_within(20) >= 2)) -> cast 207317 victim
# Death Coil (Sudden Doom)
when (victim and knows(47541)) and has_aura(81340) -> cast 47541 victim
# Clawing Shadows (burst wound)
when ((victim and knows(207311)) and ready(207311)) and aura_stacks(197147, victim) >= 1 -> cast 207311 victim
# Scourge Strike (burst wound)
when (((victim and not knows(207311)) and knows(55090)) and ready(55090)) and aura_stacks(197147, victim) >= 1 -> cast 55090 victim
# Festering Strike (build)
when ((victim and knows(85948)) and ready(85948)) and aura_stacks(197147, victim) < 4 -> cast 85948 victim
# Death Coil (RP dump)
when (victim and knows(47541)) and power(6) >= 80 -> cast 47541 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
