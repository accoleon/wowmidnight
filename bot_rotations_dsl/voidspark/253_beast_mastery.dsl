strategy voidspark
spec 253
comment Voidspark Apl_Hunter_BeastMastery (spec 253, class 3): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Hunter_BeastMastery.cpp (spec 253, class 3) by
# `tools/voidspark-compiler --dsl --publish` (25 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_hunter.dsl

# Revive Pet
when ((pet_guid and not has_pet) and knows(982)) and ready(982) -> cast 982
# Mend Pet (<=50%)
when (((has_pet and knows(136)) and ready(136)) and not find_pet_aura(136)) and pet_hp_pct <= 50 -> cast 136
# Aspect of the Turtle (<=20%)
when ((in_combat and knows(186265)) and ready(186265)) and self_hp_pct <= (under_player_attack ? 40 : 20) -> cast 186265
# Survival of the Fittest
when ((in_combat and knows(264735)) and ready(264735)) and self_hp_pct <= 60 -> cast 264735
# Exhilaration (<=50%)
when ((in_combat and knows(109304)) and ready(109304)) and self_hp_pct <= 50 -> cast 109304
# Disengage (kite 2+ melee)
when ((in_combat and knows(781)) and ready(781)) and melee_attackers_within(8) >= 2 -> cast 781
# Feign Death (drop aggro)
when ((in_combat and knows(5384)) and ready(5384)) and (self_hp_pct <= 30 and attackers >= 1) -> cast 5384
# Misdirection (tank threat)
when ((knows(34477) and ready(34477)) and group_tank) and group_tank_guid != self_guid -> cast 34477 group_tank
# Counter Shot (interrupt)
when (knows(147362) and ready(147362)) and kick_target(in_battleground or in_arena, 40) -> cast 147362 kick_target(in_battleground or in_arena, 40)
# Intimidation (interrupt fb)
when ((knows(19577) and ready(19577)) and not ready(147362)) and kick_target(in_battleground or in_arena, 40) -> cast 19577 kick_target(in_battleground or in_arena, 40)
# Binding Shot (3+ AoE)
when ((knows(109248) and ready(109248)) and enemies_within(15) >= 3) and victim_info -> cast_at 109248 at victim
# Binding Shot (3+ AoE)
when (knows(109248) and ready(109248)) and enemies_within(15) >= 3 -> cast 109248
# Primal Rage (Bloodlust)
when (((victim and has_pet) and pet_can_bloodlust) and not (((has_aura(57724) or has_aura(80354)) or has_aura(95809)) or has_aura(264689))) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> pet_cast 264667
# Bestial Wrath
when ((((victim and knows(19574)) and ready(19574)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) or ((((victim and knows(19574)) and ready(19574)) and not ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) and (attackers >= 2 or enemies_within(10) >= 2))) or (((((victim and knows(19574)) and ready(19574)) and not ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) and not (attackers >= 2 or enemies_within(10) >= 2)) and (victim_info and victim_max_hp >= max_hp)) -> cast 19574
# Bloodshed
when (((victim and has_pet) and knows(1272099)) and ready(1272099)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3) -> cast 1272099 victim
# Dire Beast
when (victim and knows(120679)) and ready(120679) -> cast 120679 victim
# Hunter's Mark (debuff)
when ((victim and knows(257284)) and ready(257284)) and not target_aura(257284) -> cast 257284 victim
# Kill Shot (<=20%)
when ((victim and knows(53351)) and ready(53351)) and (not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0) and ((victim_hp * 100) / victim_max_hp) <= 20) -> cast 53351 victim
# Barbed Shot (Frenzy)
when (((((victim and knows(217200)) and ready(217200)) and not has_pet) or ((((victim and knows(217200)) and ready(217200)) and has_pet) and not find_pet_aura(272790))) or (((((victim and knows(217200)) and ready(217200)) and has_pet) and find_pet_aura(272790)) and pet_aura_remaining(272790) <= 2500)) or ((((((victim and knows(217200)) and ready(217200)) and has_pet) and find_pet_aura(272790)) and pet_aura_remaining(272790) > 2500) and charges(217200) >= 2) -> cast 217200 victim
# Wild Thrash (Beast Cleave)
when ((((victim and knows(1264359)) and ready(1264359)) and (aoe_preference or attackers >= 2)) and has_pet) and (not find_pet_aura(118455) or pet_aura_remaining(118455) <= 1500) -> cast 1264359 victim
# Kill Command
when (((victim and has_pet) and knows(34026)) and ready(34026)) and power(2) >= 30 -> cast 34026 victim
# Cobra Shot (spender)
when ((victim and knows(193455)) and ready(193455)) and power(2) >= (35 + 30) -> cast 193455 victim
# Arcane Shot (pre-Cobra)
when (((victim and not knows(193455)) and knows(185358)) and ready(185358)) and power(2) >= (40 + 30) -> cast 185358 victim
# Steady Shot (filler)
when ((victim and not knows(217200)) and knows(56641)) and ready(56641) -> cast 56641 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
