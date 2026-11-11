strategy voidspark
spec 255
comment Voidspark Apl_Hunter_Survival (spec 255, class 3): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Hunter_Survival.cpp (spec 255, class 3) by
# `tools/voidspark-compiler --dsl --publish` (37 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_hunter.dsl

# Revive Pet
when ((pet_guid and not has_pet) and knows(982)) and ready(982) -> cast 982
# Mend Pet (<=50%)
when ((has_pet and knows(136)) and ready(136)) and pet_hp_pct <= 50 -> cast 136
# Aspect of the Turtle (<=20%)
when ((in_combat and knows(186265)) and ready(186265)) and self_hp_pct <= 20 -> cast 186265
# Survival of the Fittest
when ((in_combat and knows(264735)) and ready(264735)) and self_hp_pct <= 60 -> cast 264735
# Exhilaration (<=50%)
when ((in_combat and knows(109304)) and ready(109304)) and self_hp_pct <= 50 -> cast 109304
# Feign Death (drop aggro)
when ((in_combat and knows(5384)) and ready(5384)) and (self_hp_pct <= 30 and attackers >= 1) -> cast 5384
# Misdirection (tank threat)
when ((knows(34477) and ready(34477)) and group_tank) and group_tank_guid != self_guid -> cast 34477 group_tank
# Muzzle (interrupt)
when (knows(187707) and ready(187707)) and kick_target(in_battleground or in_arena, 5) -> cast 187707 kick_target(in_battleground or in_arena, 5)
# Counter Shot (interrupt fb)
when ((knows(147362) and ready(147362)) and not ready(187707)) and kick_target(in_battleground or in_arena, 40) -> cast 147362 kick_target(in_battleground or in_arena, 40)
# Intimidation (pet stun)
when (knows(19577) and ready(19577)) and kick_target(in_battleground or in_arena, 40) -> cast 19577 kick_target(in_battleground or in_arena, 40)
# Binding Shot (3+ AoE)
when ((knows(109248) and ready(109248)) and enemies_within(15) >= 3) and victim_info -> cast_at 109248 at victim
# Binding Shot (3+ AoE)
when (knows(109248) and ready(109248)) and enemies_within(15) >= 3 -> cast 109248
# Tar Trap (slow)
when ((knows(187698) and ready(187698)) and (enemies_within(20) >= 2 and self_hp_pct <= 50)) and victim_info -> cast_at 187698 at victim
# Tar Trap (slow)
when (knows(187698) and ready(187698)) and (enemies_within(20) >= 2 and self_hp_pct <= 50) -> cast 187698
# Aspect of the Wild (boss)
when ((victim and knows(193530)) and ready(193530)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 193530
# Primal Rage (Bloodlust)
when ((((victim and has_pet) and knows(264667)) and ready(264667)) and not (((has_aura(57724) or has_aura(80354)) or has_aura(95809)) or has_aura(264689))) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 264667
# Coordinated Assault
when ((victim and knows(360952)) and ready(360952)) and has_pet -> cast 360952
# Spearhead
when ((victim and knows(360966)) and ready(360966)) and has_pet -> cast 360966 victim
# Bestial Wrath
when ((victim and knows(19574)) and ready(19574)) and has_pet -> cast 19574
# Aspect of the Eagle (range)
when ((victim and knows(186289)) and ready(186289)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 186289
# Death Chakram
when (victim and knows(375891)) and ready(375891) -> cast 375891 victim
# Hunter's Mark (debuff)
when ((victim and knows(257284)) and ready(257284)) and not target_aura(257284) -> cast 257284 victim
# Harpoon (gap close 8-30y)
when (((((victim and knows(190925)) and ready(190925)) and victim_info) and (target_distance * target_distance) > (8 * 8)) and (target_distance * target_distance) <= (30 * 30)) and enemies_within(5) < 1 -> cast 190925 victim
# Kill Shot (<=20%)
when ((victim and knows(53351)) and ready(53351)) and (not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0) and ((victim_hp * 100) / victim_max_hp) <= 20) -> cast 53351 victim
# Wildfire Bomb
when ((victim and knows(259495)) and ready(259495)) and victim_info -> cast_at 259495 at victim
# Wildfire Bomb
when (victim and knows(259495)) and ready(259495) -> cast 259495 victim
# Steel Trap
when ((victim and knows(162488)) and ready(162488)) and victim_info -> cast_at 162488 at victim
# Steel Trap
when (victim and knows(162488)) and ready(162488) -> cast 162488
# Serpent Sting (primary)
when (victim and knows(259491)) and (not target_aura(259491) or target_aura_remaining(259491) <= 4500) -> cast 259491 victim
# Serpent Sting (expand)
when (in_combat and knows(259491)) and enemy_without_my_aura(259491, 30) -> cast 259491 enemy_without_my_aura(259491, 30)
# Kill Command
when ((victim and has_pet) and knows(259489)) and ready(259489) -> cast 259489 victim
# Butchery (2+ AoE)
when ((victim and knows(212436)) and ready(212436)) and (aoe_preference or enemies_within(8) >= 2) -> cast 212436
# Carve (2+ AoE)
when ((victim and knows(187708)) and not knows(212436)) and (aoe_preference or enemies_within(8) >= 2) -> cast 187708
# Hatchet Toss (ranged 8-30y)
when (((victim and knows(193265)) and ready(193265)) and victim_info) and ((target_distance * target_distance) > (8 * 8) and (target_distance * target_distance) <= (30 * 30)) -> cast 193265 victim
# Mongoose Bite
when ((victim and knows(259387)) and ready(259387)) and power(2) >= 30 -> cast 259387 victim
# Raptor Strike (filler)
when ((victim and knows(186270)) and not knows(259387)) and power(2) >= 30 -> cast 186270 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
